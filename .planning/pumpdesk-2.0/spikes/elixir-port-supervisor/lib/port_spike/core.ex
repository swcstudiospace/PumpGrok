defmodule PortSpike.Core do
  @moduledoc """
  GenServer that owns one Port to the external core process.

  Design ("Port by default", ARCHITECTURE.md section 2.2):

    * The core is a separate OS process. Its crash reaches this process as a
      `{port, {:exit_status, status}}` message, never as a crash of the BEAM.
    * Any exit of the core is unexpected while the host holds the Port, so this
      GenServer stops with reason `{:core_exited, status}`. The supervisor sees
      an abnormal exit and starts a fresh GenServer, which opens a fresh Port and
      so a fresh OS process. There is no in-place restart loop here: the restart
      policy lives in one place, the supervisor.
    * A caller whose request was in flight when the core died gets
      `{:error, {:core_exited, status}}` before the GenServer stops, never a hang.
    * A core that stops answering is treated like a crash: after the reply
      timeout the GenServer stops with `:core_timeout`, and `terminate/2` closes
      the Port and kills the OS process if it is still there, so no orphan stays.
    * One request at a time: the host writes a frame and waits for its reply
      inside `handle_call/3`, so replies can never be matched to the wrong caller.

  Frames: `{:packet, 4}` (4-byte big-endian length) around a payload of one
  opcode byte and little-endian unsigned integers. See priv/core_stub.py.
  """
  use GenServer
  require Logger

  @op_ping 1
  @op_add 2
  @op_crash 3
  @op_hang 4
  @default_timeout 5_000
  @u64_max 0xFFFF_FFFF_FFFF_FFFF

  # ---- client API -------------------------------------------------------

  def start_link(opts \\ []) do
    GenServer.start_link(__MODULE__, opts, name: Keyword.get(opts, :name, __MODULE__))
  end

  @doc "Round trip: returns `{:ok, :pong}`."
  def ping(server \\ __MODULE__), do: request(server, <<@op_ping>>)

  @doc "Integer request computed in the core: `{:ok, a + b}` or `{:error, {:core, \"overflow\"}}`."
  def add(a, b, server \\ __MODULE__)
      when is_integer(a) and is_integer(b) and a in 0..@u64_max and b in 0..@u64_max do
    request(server, <<@op_add, a::little-unsigned-64, b::little-unsigned-64>>)
  end

  @doc "Test hook: the core exits at once with `code` (0..255)."
  def crash(code, server \\ __MODULE__) when code in 0..255,
    do: request(server, <<@op_crash, code>>)

  @doc "Test hook: the core stops answering; the host gives up after `timeout` ms."
  def hang(timeout, server \\ __MODULE__), do: request(server, <<@op_hang>>, timeout)

  @doc "OS pid of the current core process."
  def os_pid(server \\ __MODULE__), do: GenServer.call(server, :os_pid)

  defp request(server, frame, timeout \\ @default_timeout) do
    GenServer.call(server, {:request, frame, timeout}, timeout + 1_000)
  end

  # ---- server -----------------------------------------------------------

  @impl true
  def init(opts) do
    # Trap exits so terminate/2 runs on supervisor shutdown and can make sure
    # the OS process is gone.
    Process.flag(:trap_exit, true)

    exe = Keyword.get_lazy(opts, :executable, fn -> System.find_executable("python3") end)

    script =
      Keyword.get_lazy(opts, :script, fn ->
        Application.app_dir(:port_spike, "priv/core_stub.py")
      end)

    port =
      Port.open({:spawn_executable, exe}, [
        :binary,
        {:packet, 4},
        :exit_status,
        :use_stdio,
        args: ["-I", "-u", script]
      ])

    case Port.info(port, :os_pid) do
      {:os_pid, os_pid} ->
        PortSpike.Events.publish({:started, os_pid})
        {:ok, %{port: port, os_pid: os_pid, exited: false}}

      nil ->
        {:stop, :core_failed_to_start}
    end
  end

  @impl true
  def handle_call(:os_pid, _from, state), do: {:reply, state.os_pid, state}

  def handle_call({:request, frame, timeout}, _from, %{port: port} = state) do
    # send/2 to a closed port is dropped silently; the exit_status message
    # already in the mailbox then answers the caller below.
    send(port, {self(), {:command, frame}})

    receive do
      {^port, {:data, <<0, result::binary>>}} ->
        {:reply, decode(frame, result), state}

      {^port, {:data, <<1, reason::binary>>}} ->
        {:reply, {:error, {:core, reason}}, state}

      {^port, {:exit_status, status}} ->
        state = mark_exited(state, status)
        {:stop, {:core_exited, status}, {:error, {:core_exited, status}}, state}
    after
      timeout ->
        Logger.warning("core os_pid #{state.os_pid} gave no reply in #{timeout} ms")
        {:stop, :core_timeout, {:error, :timeout}, state}
    end
  end

  @impl true
  def handle_info({port, {:exit_status, status}}, %{port: port} = state) do
    # The core died while idle (for example kill -9 from outside).
    {:stop, {:core_exited, status}, mark_exited(state, status)}
  end

  def handle_info({:EXIT, port, reason}, %{port: port} = state) do
    {:stop, {:port_closed, reason}, state}
  end

  def handle_info(_other, state), do: {:noreply, state}

  @impl true
  def terminate(_reason, %{exited: true}), do: :ok

  def terminate(_reason, %{port: port, os_pid: os_pid}) do
    # Closing the Port closes the core's stdin; a healthy core exits on EOF.
    try do
      Port.close(port)
    rescue
      ArgumentError -> :ok
    end

    unless wait_gone(os_pid, 500) do
      # Hung core: it ignored EOF, so kill it. Linux /proc check; a spike-level
      # guard, see README "Limits" on pid reuse.
      System.cmd("kill", ["-9", Integer.to_string(os_pid)], stderr_to_stdout: true)
      wait_gone(os_pid, 1_000)
    end

    PortSpike.Events.publish({:exited, os_pid, :closed_by_host})
    :ok
  end

  # ---- helpers ----------------------------------------------------------

  defp mark_exited(state, status) do
    Logger.warning("core os_pid #{state.os_pid} exited with status #{status}")
    PortSpike.Events.publish({:exited, state.os_pid, status})
    %{state | exited: true}
  end

  defp decode(<<@op_ping>>, "pong"), do: {:ok, :pong}
  defp decode(<<@op_add, _::binary>>, <<sum::little-unsigned-64>>), do: {:ok, sum}
  defp decode(_frame, other), do: {:error, {:unexpected_reply, other}}

  @doc false
  def os_pid_alive?(os_pid) do
    # A reaped process has no /proc entry; a zombie still shows state Z.
    case File.read("/proc/#{os_pid}/stat") do
      {:ok, stat} -> not String.contains?(stat, ") Z ")
      {:error, _} -> false
    end
  end

  defp wait_gone(os_pid, ms) when ms <= 0, do: not os_pid_alive?(os_pid)

  defp wait_gone(os_pid, ms) do
    if os_pid_alive?(os_pid) do
      Process.sleep(20)
      wait_gone(os_pid, ms - 20)
    else
      true
    end
  end
end
