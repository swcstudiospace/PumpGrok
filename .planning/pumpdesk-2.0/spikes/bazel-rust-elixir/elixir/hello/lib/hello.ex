defmodule Hello do
  @moduledoc "Hello-world Elixir app for the PumpDesk 2.0 Bazel spike (issue #270)."

  @doc "Returns a greeting for `name`."
  @spec greet(String.t()) :: String.t()
  def greet(name), do: "Hello, #{name}, from Elixir!"
end
