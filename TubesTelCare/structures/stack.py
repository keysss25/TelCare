class Stack:
    def __init__(self):
        self.items = []

    def push(self, page):
        self.items.append(page)

    def pop(self):
        if self.is_empty():
            return None
        return self.items.pop()

    def peek(self):
        if self.is_empty():
            return None
        return self.items[-1]

    def is_empty(self):
        return len(self.items) == 0

    def get_history(self):
        return self.items.copy()

    def clear(self):
        self.items.clear()