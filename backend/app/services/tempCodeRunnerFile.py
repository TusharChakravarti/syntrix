if name_node:

                    parameter_name = source_bytes[name_node.start_byte:name_node.end_byte].decode("utf-8")
    
                    parameters.append(parameter_name)