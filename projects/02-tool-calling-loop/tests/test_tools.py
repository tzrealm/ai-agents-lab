import pytest

from tools import DEFAULT_TOOLS, ToolError, ToolRegistry, calculate, convert_units, get_weather


def test_calculator_evaluates_arithmetic() -> None:
    assert calculate("(3 + 4) * 12") == "84"
    assert calculate("(18.5 + 24) / 2") == "21.25"
    assert calculate("-2 ** 3") == "-8"


@pytest.mark.parametrize("expression", ["avg(1, 2)", "__import__('os')", "x + 1", "2 ** 1000"])
def test_calculator_rejects_unsafe_or_unsupported_input(expression: str) -> None:
    with pytest.raises(ToolError):
        calculate(expression)


def test_calculator_division_by_zero_is_a_tool_error() -> None:
    with pytest.raises(ToolError, match="Division by zero"):
        calculate("1 / 0")


def test_weather_lookup_is_case_insensitive_and_lists_known_cities_on_miss() -> None:
    assert get_weather("  paris ").startswith("Paris: 18.5")
    with pytest.raises(ToolError, match="Known cities: Paris"):
        get_weather("Atlantis")


def test_unit_conversion() -> None:
    assert convert_units(18.5, "c", "f") == "18.5 c = 65.3 f"
    assert convert_units(1, "mi", "km") == "1 mi = 1.6093 km"
    with pytest.raises(ToolError, match="same kind"):
        convert_units(1, "km", "kg")
    with pytest.raises(ToolError, match="temperature"):
        convert_units(1, "c", "m")


def test_registry_turns_failures_into_error_results() -> None:
    registry = ToolRegistry(DEFAULT_TOOLS)
    assert registry.execute("calculator", {"expression": "2 + 2"}).content == "4"

    unknown = registry.execute("send_email", {})
    assert unknown.is_error and "Available tools" in unknown.content

    missing = registry.execute("get_weather", {})
    assert missing.is_error and "city" in missing.content

    extra = registry.execute("get_weather", {"city": "Paris", "units": "f"})
    assert extra.is_error and "Unexpected" in extra.content


def test_definitions_have_name_description_and_schema() -> None:
    for definition in ToolRegistry(DEFAULT_TOOLS).definitions():
        assert set(definition) == {"name", "description", "input_schema"}
        assert definition["input_schema"]["type"] == "object"
