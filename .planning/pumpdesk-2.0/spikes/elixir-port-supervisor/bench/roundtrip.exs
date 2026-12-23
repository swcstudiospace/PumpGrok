# Rough Port round-trip timing for the stub core. Run with:
#   mix run bench/roundtrip.exs [count]
#
# This times a Python stub, not the Rattle core, so the numbers are only a
# first sense of the pipe cost. Phase 2.0-P4 measures the real thing.
count =
  case System.argv() do
    [n] -> String.to_integer(n)
    _ -> 10_000
  end

alias PortSpike.Core

# Warm up.
for _ <- 1..500, do: {:ok, :pong} = Core.ping()

samples =
  for _ <- 1..count do
    t0 = System.monotonic_time(:nanosecond)
    {:ok, :pong} = Core.ping()
    System.monotonic_time(:nanosecond) - t0
  end
  |> Enum.sort()
  |> List.to_tuple()

pct = fn p -> elem(samples, min(count - 1, trunc(p * count))) / 1_000 end

IO.puts("Port round trip, #{count} pings to the Python stub (microseconds):")
IO.puts("  p50   #{Float.round(pct.(0.50), 1)}")
IO.puts("  p99   #{Float.round(pct.(0.99), 1)}")
IO.puts("  p99.9 #{Float.round(pct.(0.999), 1)}")
IO.puts("  max   #{Float.round(elem(samples, count - 1) / 1_000, 1)}")
