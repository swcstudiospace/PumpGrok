import Config

# Restart limits, read by PortSpike.Application at start.
#
# Core subtree: the core may crash 3 times in 5 seconds and is restarted each
# time. A 4th crash inside that window makes PortSpike.CoreSupervisor give up.
config :port_spike, :core_restarts, max_restarts: 3, max_seconds: 5

# Top supervisor: it restarts the whole core subtree (and any other child)
# once per 60 seconds. A second give-up inside that window stops the
# application; see README.md, "Crash loops".
config :port_spike, :top_restarts, max_restarts: 1, max_seconds: 60
