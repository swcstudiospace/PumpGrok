defmodule PortSpike.Application do
  @moduledoc """
  Supervision tree for the spike:

      PortSpike.Supervisor          one_for_one, top_restarts (1 in 60 s)
      ├── PortSpike.Events          Registry, core start and exit events
      ├── PortSpike.Seat            stand-in for a seat that must stay up
      └── PortSpike.CoreSupervisor  one_for_one, core_restarts (3 in 5 s)
          └── PortSpike.Core        GenServer that owns the Port
  """
  use Application

  @impl true
  def start(_type, _args) do
    top = Application.get_env(:port_spike, :top_restarts, max_restarts: 1, max_seconds: 60)

    children = [
      {Registry, keys: :duplicate, name: PortSpike.Events},
      PortSpike.Seat,
      PortSpike.CoreSupervisor
    ]

    Supervisor.start_link(children,
      strategy: :one_for_one,
      name: PortSpike.Supervisor,
      max_restarts: Keyword.fetch!(top, :max_restarts),
      max_seconds: Keyword.fetch!(top, :max_seconds)
    )
  end
end
