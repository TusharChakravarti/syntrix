import tree_sitter_python as tspython
from tree_sitter import Language,Parser

# python grammar
PYTHON_LANGUAGE = Language(tspython.language())

parser = Parser(PYTHON_LANGUAGE)

source_code = """
def greet(name):
    message = "Hello" + name
    return message

greet("Syntrix")
"""


# convert into bytes
source_bytes = source_code.encode("utf-8")

# Parse source code
tree = parser.parse(source_bytes)

# get the root node

root_node = tree.root_node

# print(root_node)

# Inspect root node
print("Node type:",root_node.type)
print("Is named:",root_node.is_named)
print("Number of children:",root_node.child_count)

# Inspect direct children of root

for child in root_node.children:
    print("Child type:",child.type)


function_node = root_node.children[0]

# print("Function node type:",function_node.type)
# print("Function node is named:",function_node.is_named)
# print("Function node children:",function_node.child_count)

# # Inspect its direct children

# for child in function_node.children:
#     print("child:",child.type)


# print("\nAll children:")

# for child in function_node.children:
#     print(child.type)

# print("\nNamed children:")

# for child in function_node.named_children:
#     print(child.type)
    


# name_node = function_node.child_by_field_name("name")

# print(name_node)
# print(name_node.type)

# function_name = source_bytes[
#     name_node.start_byte:name_node.end_byte
# ].decode("utf-8")

# print("Function Name:",function_name)


# parameter_node = function_node.child_by_field_name("parameters")
# body_node = function_node.child_by_field_name("body")

# print("Parameters:",source_bytes[parameter_node.start_byte:parameter_node.end_byte].decode("utf-8"))
# print("Body:",source_bytes[body_node.start_byte:body_node.end_byte].decode("utf-8"))

def extract_function(node):
    if node.ty




extract_function(root_node)