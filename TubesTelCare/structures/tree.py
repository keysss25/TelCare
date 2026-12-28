class TreeNode:
    def __init__(self, name):
        self.name = name
        self.children = []

    def add_child(self, child):
        self.children.append(child)


class CategoryTree:
    def __init__(self):
        self.root = TreeNode("Kategori Konseling")

    def add_category(self, category):
        node = TreeNode(category)
        self.root.add_child(node)
        return node

    def add_subcategory(self, parent_name, subcategory):
        parent = self.find(parent_name)

        if parent:
            parent.add_child(TreeNode(subcategory))
            return True

        return False

    def find(self, name):
        def search(node):
            if node.name == name:
                return node

            for child in node.children:
                result = search(child)
                if result:
                    return result

            return None

        return search(self.root)

    def get_categories(self):
        return [child.name for child in self.root.children]

    def get_subcategories(self, category):
        node = self.find(category)
        return [child.name for child in node.children] if node else []