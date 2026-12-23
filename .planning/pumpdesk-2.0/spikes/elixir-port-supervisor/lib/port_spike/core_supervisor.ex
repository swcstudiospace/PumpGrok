defmodule PortSpike.CoreSupervisor do
  @moduledoc """
  Owns the core subtree. Restarts `PortSpike.Core` whenever it stops
  abnormally (which it does whenever the external core process exits), up to
  `core_restarts` in its window. Past that it exits, and the top supervisor
  decides what happens next.
  """
  use Supervisor

  def start_link(opts \\ []) do
    Supervisor.start_link(__MODULE__, opts, name: Keyword.get(opts, :name, __MODULE__))
  end

  @impl true
  def init(opts) do
    limits =
      Keyword.get_lazy(opts, :restarts, fn ->
        Application.get_env(:port_spike, :core_restarts, max_restarts: 3, max_seconds: 5)
      end)

    core_opts = Keyword.get(opts, :core, [])

    Supervisor.init([{PortSpike.Core, core_opts}],
      strategy: :one_for_one,
      max_restarts: Keyword.fetch!(limits, :max_restarts),
      max_seconds: Keyword.fetch!(limits, :max_seconds)
    )
  end
end
