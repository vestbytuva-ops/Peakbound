import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame as pg

from game.game import Game


class MenuInputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pg.init()
        cls.screen = pg.display.set_mode((1280, 720))

    @classmethod
    def tearDownClass(cls):
        pg.quit()

    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.game = Game(1280, 720, Path(directory.name) / "save.json")
        self.game.action("home")
        self.game.draw(self.screen)

    def button(self, action):
        return next(b.rect.center for b in self.game.ui.buttons if b.action == action)

    def mouse(self, event_type, position):
        self.game.handle_event(pg.event.Event(event_type, pos=position, button=1))

    def test_enter_uses_menu_focus_immediately(self):
        position = self.button("garage")
        self.mouse(pg.MOUSEMOTION, position)
        self.mouse(pg.MOUSEMOTION, (3, 3))
        self.game.handle_event(pg.event.Event(pg.KEYDOWN, key=pg.K_RETURN))
        self.assertEqual(self.game.state, "garage")

    def test_click_only_activates_the_button_pressed(self):
        position = self.button("garage")
        self.mouse(pg.MOUSEBUTTONUP, position)
        self.mouse(pg.MOUSEBUTTONDOWN, self.button("route"))
        self.mouse(pg.MOUSEBUTTONUP, position)
        self.assertEqual(self.game.state, "menu")
        self.mouse(pg.MOUSEBUTTONDOWN, position)
        self.mouse(pg.MOUSEBUTTONUP, position)
        self.assertEqual(self.game.state, "garage")

    def test_losing_window_focus_cancels_a_press(self):
        position = self.button("garage")
        self.mouse(pg.MOUSEBUTTONDOWN, position)
        self.game.handle_event(pg.event.Event(pg.WINDOWFOCUSLOST))
        self.mouse(pg.MOUSEBUTTONUP, position)
        self.assertEqual(self.game.state, "menu")
