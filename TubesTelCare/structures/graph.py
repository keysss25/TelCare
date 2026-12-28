class Graph:
    def __init__(self):
        self.adjacency_list = {}

    def add_vertex(self, vertex):
        if vertex not in self.adjacency_list:
            self.adjacency_list[vertex] = []

    def add_edge(self, counselor, specialty):
        self.add_vertex(counselor)
        self.add_vertex(specialty)

        if specialty not in self.adjacency_list[counselor]:
            self.adjacency_list[counselor].append(specialty)

        if counselor not in self.adjacency_list[specialty]:
            self.adjacency_list[specialty].append(counselor)

    def get_connections(self, vertex):
        return self.adjacency_list.get(vertex, [])

    def get_counselors_by_specialty(self, specialty):
        return [
            item for item in self.adjacency_list.get(specialty, [])
            if item in self.adjacency_list
        ]