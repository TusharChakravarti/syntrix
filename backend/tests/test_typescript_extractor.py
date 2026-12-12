
from app.services.extractors.typescript_extractor import (
    parse_typescript_source,
)


def test_typescript_parses_valid_source():
    result = parse_typescript_source(
        "const answer: number = 42;"
    )
    assert result["has_syntax_errors"] is False


def test_extracts_functions_and_parameters():
    result = parse_typescript_source("""
function add(a: number, b: number = 2): number {
    return a + b;
}
""")
    function = result["functions"][0]

    assert function["name"] == "add"
    assert len(function["parameters"]) == 2
    assert function["parameters"][0]["annotation"] == ": number"
    assert function["metadata"]["return_type"] == ": number"


def test_extracts_arrow_functions():
    result = parse_typescript_source("""
const add = (a: number, b: number): number => a + b;
""")
    assert any(
        function["name"] == "add"
        and function["metadata"]["is_arrow_function"]
        for function in result["functions"]
    )


def test_extracts_classes_and_methods():
    result = parse_typescript_source("""
class UserService {
    getUser(id: number): string {
        return "user";
    }
}
""")
    cls = result["classes"][0]

    assert cls["name"] == "UserService"
    assert cls["methods"][0]["name"] == "getUser"
    assert cls["methods"][0]["parameters"][0]["annotation"] == ": number"


def test_extracts_interfaces():
    result = parse_typescript_source("""
interface User {
    id: number;
    name: string;
}
""")
    interface = result["classes"][0]

    assert interface["name"] == "User"
    assert interface["metadata"]["kind"] == "interface"
    assert len(interface["metadata"]["members"]) == 2


def test_extracts_type_aliases():
    result = parse_typescript_source("""
type UserId = string | number;
""")
    aliases = result["metadata"]["type_aliases"]

    assert aliases[0]["name"] == "UserId"
    assert aliases[0]["value"] == "string | number"


def test_extracts_enums():
    result = parse_typescript_source("""
enum Status {
    Active,
    Inactive
}
""")
    enum = result["classes"][0]

    assert enum["name"] == "Status"
    assert enum["metadata"]["kind"] == "enum"
    assert len(enum["metadata"]["members"]) == 2



def test_extracts_imports_and_exports():
    result = parse_typescript_source("""
import { User as AppUser } from "./models";

export interface User {
    id: number;
}
""")

    assert len(result["imports"]) == 1

    import_info = result["imports"][0]

    assert import_info["module"] == "./models"
    assert import_info["is_relative"] is True
    assert len(import_info["imports"]) == 1

    imported_symbol = import_info["imports"][0]

    assert imported_symbol["name"] == "User"
    assert imported_symbol["alias"] == "AppUser"
    assert imported_symbol["kind"] == "named"
    assert imported_symbol["is_type_only"] is False

    assert len(result["exports"]) == 1

    exported_symbol = result["exports"][0]

    assert exported_symbol["name"] == "User"
    assert exported_symbol["kind"] == "interface"
    assert exported_symbol["alias"] == "User"
    assert exported_symbol["is_type_only"] is True
    assert exported_symbol["is_default"] is False
    assert exported_symbol["is_reexport"] is False



def test_extracts_function_calls():
    result = parse_typescript_source("""
function main() {
    fetchUser(1);
    database.connect();
}
""")
    names = {call["function"] for call in result["function_calls"]}

    assert "fetchUser" in names
    assert "connect" in names


def test_extracts_async_and_generics():
    result = parse_typescript_source("""
class Repository<T> {
    async get(id: number): Promise<T> {
        return load(id);
    }
}
""")
    method = result["classes"][0]["methods"][0]

    assert method["is_async"] is True
    assert method["metadata"]["return_type"] == ": Promise<T>"
    assert result["classes"][0]["metadata"]["type_parameters"] == "<T>"


def test_extracts_tsx_components():
    result = parse_typescript_source("""
interface Props {
    name: string;
}

export const Greeting = ({ name }: Props) => {
    return <div>Hello {name}</div>;
};
""", file_path="Greeting.tsx", tsx=True)

    greeting = next(
        function for function in result["functions"]
        if function["name"] == "Greeting"
    )

    assert greeting["metadata"]["contains_jsx"] is True


def test_detects_syntax_errors():
    result = parse_typescript_source("""
function broken( {
    return 42;
}
""")
    assert result["has_syntax_errors"] is True


def test_normalizes_typescript_structure():
    from app.services.code_structure_adapter import (
        normalize_typescript_structure,
    )

    extracted = parse_typescript_source(
        "const answer: number = 42;"
    )
    normalized = normalize_typescript_structure(extracted)

    assert normalized.language == "typescript"
    assert normalized.has_syntax_errors is False
