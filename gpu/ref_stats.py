import numpy as np

class OnlineStats:
    def __init__(self):
        self.n = 0
        self.mean = 0.0
        self.m2 = 0.0
    
    def update_batch(self, x):
        if len(x) == 0:
            return
        x = np.asarray(x)
        n_new = len(x)
        mean_new = np.mean(x)
        m2_new = np.sum((x - mean_new) ** 2)
        
        if self.n == 0:
            self.n = n_new
            self.mean = mean_new
            self.m2 = m2_new
        else:
            n_old, mean_old, m2_old = self.n, self.mean, self.m2
            self.n = n_old + n_new
            self.mean = (n_old * mean_old + n_new * mean_new) / self.n
            self.m2 = m2_old + m2_new + (n_old * n_new * (mean_old - mean_new) ** 2) / self.n
    
    @property
    def var(self):
        if self.n < 2:
            return 0.0
        elif self.n == 1:
            return 0.0
        else:
            return self.m2 / self.n
    
    @property
    def std(self):
        return np.sqrt(self.var)
    
    def merge(self, other):
        if other.n == 0:
            return
        n1, mean1, m21 = self.n, self.mean, self.m2
        n2, mean2, m22 = other.n, other.mean, other.m2
        
        self.n = n1 + n2
        self.mean = (n1 * mean1 + n2 * mean2) / self.n
        self.m2 = m21 + m22 + (n1 * n2 * (mean1 - mean2) ** 2) / self.n
    
    def as_dict(self):
        return {"n": self.n, "mean": self.mean, "var": self.var, "std": self.std}
