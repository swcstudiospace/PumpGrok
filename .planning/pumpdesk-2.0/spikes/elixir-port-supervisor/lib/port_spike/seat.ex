defmodule PortSpike.Seat do
  @moduledoc """
  Stand-in for one of the desk's seats: a sibling of the core subtree that
  must keep running, with the same pid and state, while the core crashes.
  It counts the core events it has seen.
  """
  use GenServer

  def start_link(_opts), do: GenServer.start_link(__MODULE__, :ok, name: __MODULE__)

  def seen, do: GenServer.call(__MODULE__, :seen)

  @impl true
  def init(:ok) do
    PortSpike.Events.subscribe()
    {:ok, %{started: 0, exited: 0}}
  end

  @impl true
  def handle_call(:seen, _from, state), do: {:reply, state, state}

  @impl true
  def handle_info({:core_event, {:started, _os_pid}}, s),
    do: {:noreply, %{s | started: s.started + 1}}

  def handle_info({:core_event, {:exited, _os_pid, _status}}, s),
    do: {:noreply, %{s | exited: s.exited + 1}}

  def handle_info(_other, s), do: {:noreply, s}
end
