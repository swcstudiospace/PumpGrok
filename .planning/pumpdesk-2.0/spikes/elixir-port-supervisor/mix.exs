defmodule PortSpike.MixProject do
  use Mix.Project

  # PumpDesk 2.0 spike (issue #271): supervise a crashing Port.
  # No dependencies at all: only Elixir, OTP and the stub core in priv/.
  def project do
    [
      app: :port_spike,
      version: "0.1.0",
      elixir: "~> 1.18",
      start_permanent: false,
      deps: []
    ]
  end

  def application do
    [
      extra_applications: [:logger],
      mod: {PortSpike.Application, []}
    ]
  end
end
