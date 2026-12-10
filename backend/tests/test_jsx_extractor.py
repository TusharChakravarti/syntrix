from app.services.extractors.javascript_extractor import (
    parse_javascript_source,
)


def test_jsx_component_parses_without_syntax_errors():
    source = """
    import React from "react";

    export default function App() {
        return (
            <div>
                <h1>Hello</h1>
                <Button label="Click me" />
            </div>
        );
    }

    function Button({ label }) {
        return <button>{label}</button>;
    }
    """

    result = parse_javascript_source(
        source,
        file_path="App.jsx",
    )

    assert result["has_syntax_errors"] is False


def test_jsx_components_are_extracted_as_functions():
    source = """
    function Button() {
        return <button>Click</button>;
    }

    const App = () => <Button />;
    """

    result = parse_javascript_source(
        source,
        file_path="App.jsx",
    )

    function_names = {
        function_info["name"]
        for function_info in result["functions"]
    }

    assert "Button" in function_names
    assert "App" in function_names