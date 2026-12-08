class ScanGate:
    def __init__(self): self.phase='accept'
    def deliver(self): self.phase='deliver'
    def fill(self, operation, *args, **kwargs):
        self.phase='accept'
        result=operation(*args, **kwargs)
        if result in ('accepted','full'): self.phase='scan'
        return result
    def read(self, capture, reader):
        return reader(capture()) if self.phase=='scan' else []
