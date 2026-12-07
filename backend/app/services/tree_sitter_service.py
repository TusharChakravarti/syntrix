import tree_sitter_python as tspython
from tree_sitter import Language,Parser

# python grammar
PYTHON_LANGUAGE = Language(tspython.language())

parser = Parser(PYTHON_LANGUAGE)

source_code = """
class User:

    def __init__(self, name, age):
        self.name = name
        self.age = age

    def get_name(self):
        return self.name
"""


# convert into bytes
source_bytes = source_code.encode("utf-8")

# Parse source code
tree = parser.parse(source_bytes)

# get the root node

root_node = tree.root_node


extracted_functions = []
def extract_function(node):
    if node.type == "function_definition":

      
        name_node = node.child_by_field_name("name")
        parameter_node = node.child_by_field_name("parameters")

        function_name = source_bytes[name_node.start_byte:name_node.end_byte].decode("utf-8")

        parameters = []

        for parameter in parameter_node.named_children:
            name_node = None
  

        

            for child in parameter.named_children:
                if(child.type == "identifier"):
                    name_node = child
                    break

            if name_node:
                parameter_name = source_bytes[name_node.start_byte:name_node.end_byte].decode("utf-8")

                parameters.append(parameter_name)

        function_info = {
            "name":function_name,
            "parameters":parameters,
            "start_line":node.start_point.row+1,
            "end_line":node.end_point.row+1,
            "start_byte":node.start_byte,
            "end_byte":node.end_byte

        }
        extracted_functions.append(function_info)

      


    for child in node.children:
        extract_function(child)




# extract_function(root_node)
# print(extracted_functions)

extracted_classes = []
def inspect_classes(node):
   if(node.type=="class_definition"):
       print("class found")

       name_node= node.child_by_field_name("name")
       body_node = node.child_by_field_name("body")

    

       class_name= source_bytes[name_node.start_byte:name_node.end_byte].decode("utf-8")
       methods = []
    
       for child in body_node.named_children:
          if child.type == "function_definition":
            method_name_node = child.child_by_field_name("name")
            parameter_node = child.child_by_field_name("parameters")

            method_name = source_bytes[method_name_node.start_byte:method_name_node.end_byte].decode("utf-8")

            parameters = []

            for parameter in parameter_node.named_children:
                name_node = None

                if parameter.type =="identifier":
                    name_node = parameter
                else:
                    for param_child in parameter.named_children:

                        if param_child.type == "identifier":

                          name_node = param_child

                          break

                if name_node:

                    parameter_name = source_bytes[name_node.start_byte:name_node.end_byte].decode("utf-8")
    
                    parameters.append(parameter_name)

            method_type = (
                "constructor" if method_name == "__init__" else "method"
            )

            method_info = {
                "name":method_name,
                "type":method_type,
                "parameters":parameters,
                "start_line":child.start_point.row+1,
                "end_line":child.end_point.row + 1
            }

            methods.append(method_info)



                    




  

        
       class_info ={
           "name":class_name,
           "methods":methods
       }

       extracted_classes.append(class_info)

        

      

   for child in node.children:
       inspect_classes(child)

    
   



inspect_classes(root_node)

print(extracted_classes)


