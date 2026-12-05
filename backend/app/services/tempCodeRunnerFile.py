

def traverse_tree(node):
    print(node.type)

    for child in node.children:
        traverse_tree(child)

print("\n--- Complete Syntax Tree Traversal ---")
traverse_tree(root_node)
