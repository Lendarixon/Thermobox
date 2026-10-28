import numpy as np


class OnlineStats:
    def __init__(self):
        self.n = 0
        self.mean = 0.0
        self.m2 = 0.0

    def update_batch(self, x):
        x = np.asarray(x)
        if x.size == 0:
            return
        b_n = x.size
        b_mean = float(x.mean())
        b_m2 = float(((x - b_mean) ** 2).sum())
        if self.n == 0:
            self.n = int(b_n)
            self.mean = b_mean
            self.m2 = b_m2
            return
        delta = b_mean - self.mean
        n = self.n + b_n
        self.m2 = self.m2 + b_m2 + delta * delta * self.n * b_n / n
        self.mean = self.mean + delta * b_n / n
        self.n = int(n)

    @property
    def var(self):
        if self.n == 0:
            return 0.0
        return float(self.m2 / self.n)

    @property
    def std(self):
        return float(np.sqrt(self.var))

    def merge(self, other):
        if other.n == 0:
            return
        if self.n == 0:
            self.n = int(other.n)
            self.mean = float(other.mean)
            self.m2 = float(other.m2)
            return
        delta = float(other.mean) - self.mean
        n = self.n + other.n
        self.m2 = self.m2 + float(other.m2) + delta * delta * self.n * other.n / n
        self.mean = self.mean + delta * other.n / n
        self.n = int(n)

    def as_dict(self):
        return {"n": self.n, "mean": float(self.mean), "var": float(self.var), "std": float(self.std)}
