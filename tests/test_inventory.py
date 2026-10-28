from thermobox.contracts import alloc_agents
from thermobox import inventory as inv

def test_add_remove():
    a = alloc_agents(2)
    assert inv.add(a, 0, 3, 5.0) == 5.0
    assert inv.add(a, 0, 3, 1.0) == 1.0
    assert inv.total_qty(a, 0, 3) == 6.0
    assert inv.remove(a, 0, 3, 10) == 6.0
    assert inv.contents(a, 0) == {}
    for c in range(8):
        inv.add(a, 1, c, 1.0)
    assert inv.add(a, 1, 99, 1.0) == 0.0
