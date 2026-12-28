class Queue:
    def __init__(self):
        self.items = []

    def enqueue(self, booking):
        self.items.append(booking)

    def dequeue(self):
        if self.is_empty():
            return None
        return self.items.pop(0)

    def peek(self):
        if self.is_empty():
            return None
        return self.items[0]

    def is_empty(self):
        return len(self.items) == 0

    def size(self):
        return len(self.items)

    def get_all(self):
        return self.items.copy()

    def remove(self, booking_id):
        for index, booking in enumerate(self.items):
            if booking["id"] == booking_id:
                return self.items.pop(index)
        return None