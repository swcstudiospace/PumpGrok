ExUnit.start(trace: true)

defmodule HelloTest do
  use ExUnit.Case, async: true

  test "greets by name" do
    assert Hello.greet("PumpDesk") == "Hello, PumpDesk, from Elixir!"
  end
end
