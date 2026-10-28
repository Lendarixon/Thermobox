import os, sys
os.environ['SDL_VIDEODRIVER']='dummy'; os.environ['PYGAME_HIDE_SUPPORT_PROMPT']='1'
import pygame
from thermobox.contracts import WorldConfig
from thermobox.sim import Sim
from ui.game import Game
from ui.window import Window
g = Game(Sim(WorldConfig(seed=1, n_agents=1500, max_agents=20000)))
for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 300):
    g.update(1/30, force=True)
w = Window(g); w.draw()
pygame.image.save(w.screen, 'reports/ui_shot.png'); print('tick', g.sim.tick)
