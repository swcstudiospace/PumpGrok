defmodule PortSpikeTest do
  # Not async: every test restarts the one application tree.
  use ExUnit.Case, async: false

  alias PortSpike.{Core, Seat}

  @u64_max 0xFFFF_FFFF_FFFF_FFFF

  setup do
    # A fresh tree per test, so restart counts in one test never leak into
    # the next one's restart window.
    _ = Application.stop(:port_spike)
    {:ok, _} = Application.ensure_all_started(:port_spike)
    on_exit(fn -> {:ok, _} = Application.ensure_all_started(:port_spike) end)

    # Registry.register links this test process to the Registry, so trap
    # exits: tests that stop the application must not die with it.
    Process.flag(:trap_exit, true)
    :ok = PortSpike.Events.subscribe()
    os_pid = await_core()

    %{
      beam_os_pid: System.pid(),
      top: Process.whereis(PortSpike.Supervisor),
      core_sup: Process.whereis(PortSpike.CoreSupervisor),
      seat: Process.whereis(PortSpike.Seat),
      os_pid: os_pid
    }
  end

  describe "(1) round trip" do
    test "ping, integer add and a refused overflow come back from the external process", ctx do
      assert Core.ping() == {:ok, :pong}
      assert Core.add(2, 3) == {:ok, 5}
      assert Core.add(@u64_max - 1, 1) == {:ok, @u64_max}
      assert Core.add(@u64_max, 1) == {:error, {:core, "overflow"}}

      for _ <- 1..200, do: assert(Core.ping() == {:ok, :pong})

      # Still the same OS process: no request caused a restart.
      assert Core.os_pid() == ctx.os_pid
      assert ctx.os_pid != String.to_integer(ctx.beam_os_pid)
    end
  end

  describe "(2) restart after the external process crashes" do
    test "clean non-zero exit: new OS pid, requests work again", ctx do
      old = ctx.os_pid

      # The in-flight caller gets an error, not a hang.
      assert Core.crash(3) == {:error, {:core_exited, 3}}
      assert_receive {:core_event, {:exited, ^old, 3}}, 2_000
      assert_receive {:core_event, {:started, new}}, 2_000

      assert new != old
      assert await_core() == new
      assert Core.ping() == {:ok, :pong}
      assert Core.add(40, 2) == {:ok, 42}
      refute Core.os_pid_alive?(old)
      assert_host_unchanged(ctx)
    end

    test "kill -9 of the OS pid from outside: new OS pid, requests work again", ctx do
      old = ctx.os_pid
      {_, 0} = System.cmd("kill", ["-9", Integer.to_string(old)])

      # The BEAM reports death by signal N as exit status 128 + N.
      assert_receive {:core_event, {:exited, ^old, 137}}, 2_000
      assert_receive {:core_event, {:started, new}}, 2_000

      assert new != old
      assert await_core() == new
      assert Core.ping() == {:ok, :pong}
      refute Core.os_pid_alive?(old)
      assert_host_unchanged(ctx)
    end

    test "hung core: reply timeout, the old process is killed, a new one answers", ctx do
      old = ctx.os_pid

      assert Core.hang(300) == {:error, :timeout}
      assert_receive {:core_event, {:exited, ^old, :closed_by_host}}, 3_000
      assert_receive {:core_event, {:started, new}}, 3_000

      assert new != old
      assert await_core() == new
      refute Core.os_pid_alive?(old)
      assert_host_unchanged(ctx)
    end
  end

  describe "(3) the host stays up" do
    test "mixed crashes inside the restart budget leave every host pid unchanged", ctx do
      first = ctx.os_pid
      assert Core.crash(1) == {:error, {:core_exited, 1}}
      second = await_new_core(first)

      {_, 0} = System.cmd("kill", ["-9", Integer.to_string(second)])
      third = await_new_core(second)

      assert Enum.uniq([first, second, third]) == [first, second, third]
      assert Core.ping() == {:ok, :pong}
      assert_host_unchanged(ctx)

      # The sibling seat kept running and saw every event.
      assert %{started: started, exited: 2} = Seat.seen()
      assert started >= 3
    end

    test "stopping the application closes the Port and leaves no core OS process", ctx do
      :ok = Application.stop(:port_spike)
      assert wait_until(fn -> not Core.os_pid_alive?(ctx.os_pid) end)
    end
  end

  describe "(4) crash loops beyond max_restarts" do
    test "4 crashes in 5 s: the core supervisor gives up, the top supervisor restarts it once",
         ctx do
      ref = Process.monitor(ctx.core_sup)
      pids = crash_n(4)

      assert_receive {:DOWN, ^ref, :process, _, :shutdown}, 3_000

      new_os = await_core()
      new_core_sup = Process.whereis(PortSpike.CoreSupervisor)

      assert new_core_sup != ctx.core_sup
      assert new_os not in pids
      assert Core.ping() == {:ok, :pong}

      # Escalation stopped one level up: top supervisor and seat untouched.
      assert Process.whereis(PortSpike.Supervisor) == ctx.top
      assert Process.whereis(PortSpike.Seat) == ctx.seat
      assert app_running?()
      assert Enum.all?(pids, &(not Core.os_pid_alive?(&1)))
    end

    test "a second give-up within 60 s stops the application; the BEAM stays up, no orphans",
         ctx do
      top_ref = Process.monitor(ctx.top)

      first_loop = crash_n(4)
      # Wait for the top supervisor to bring the core subtree back.
      assert wait_until(fn ->
               pid = Process.whereis(PortSpike.CoreSupervisor)
               pid != nil and pid != ctx.core_sup
             end)

      second_loop = crash_n(4)

      assert_receive {:DOWN, ^top_ref, :process, _, :shutdown}, 3_000
      assert wait_until(fn -> not app_running?() end)

      # The node is still here: this test process and the BEAM OS process.
      assert System.pid() == ctx.beam_os_pid
      assert Process.alive?(self())
      assert Process.whereis(PortSpike.Seat) == nil

      for os_pid <- first_loop ++ second_loop do
        assert wait_until(fn -> not Core.os_pid_alive?(os_pid) end)
      end
    end
  end

  # ---- helpers ------------------------------------------------------------

  defp assert_host_unchanged(ctx) do
    assert System.pid() == ctx.beam_os_pid
    assert Process.whereis(PortSpike.Supervisor) == ctx.top
    assert Process.whereis(PortSpike.CoreSupervisor) == ctx.core_sup
    assert Process.whereis(PortSpike.Seat) == ctx.seat
    assert Process.alive?(ctx.top)
    assert app_running?()
  end

  defp app_running? do
    Enum.any?(Application.started_applications(), fn {app, _, _} -> app == :port_spike end)
  end

  # Crash the current core n times in a row, each time waiting for the
  # replacement to answer first. Returns the OS pids that were crashed.
  defp crash_n(n) do
    Enum.map(1..n, fn _ ->
      os_pid = await_core()
      assert Core.crash(7) == {:error, {:core_exited, 7}}
      os_pid
    end)
  end

  defp await_new_core(old) do
    assert wait_until(fn -> match?({:ok, pid} when pid != old, current_core()) end)
    {:ok, pid} = current_core()
    pid
  end

  # OS pid of a core that answers a ping right now.
  defp await_core do
    assert wait_until(fn -> match?({:ok, _}, current_core()) end)
    {:ok, pid} = current_core()
    pid
  end

  defp current_core do
    with pid when is_pid(pid) <- Process.whereis(Core),
         {:ok, :pong} <- Core.ping(pid) do
      {:ok, Core.os_pid(pid)}
    else
      _ -> :none
    end
  catch
    :exit, _ -> :none
  end

  defp wait_until(fun, timeout \\ 3_000) do
    cond do
      fun.() -> true
      timeout <= 0 -> false
      true -> Process.sleep(10) && wait_until(fun, timeout - 10)
    end
  end
end
