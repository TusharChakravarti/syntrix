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