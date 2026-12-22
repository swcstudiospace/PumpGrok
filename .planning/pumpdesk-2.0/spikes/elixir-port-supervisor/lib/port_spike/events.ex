defmodule PortSpike.Events do
  @moduledoc """
  Core lifecycle events over a duplicate-key Registry (standard library, no
  dependency). Subscribers receive `{:core_event, event}` where event is
  `{:started, os_pid}` or `{:exited, os_pid, exit_status}`.
  """

  @key :core

  def subscribe do
    {:ok, _} = Registry.register(__MODULE__, @key, nil)
    :ok
  end

  def publish(event) do
    # Registry may be absent while the tree is shutting down; events are best effort.
    if Process.whereis(__MODULE__) do
      Registry.dispatch(__MODULE__, @key, fn entries ->
        for {pid, _} <- entries, do: send(pid, {:core_event, event})
      end)
    end

    :ok
  end
end
