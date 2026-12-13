"""Start Peakbound and fit the game to the window."""

import pygame as pg

from game.game import Game

WIDTH = 1280
HEIGHT = 720
FPS = 60


def fit_viewport(size: tuple[int, int]) -> pg.Rect:
    """Fit the game on screen without stretching it."""
    return pg.Rect(0, 0, WIDTH, HEIGHT).fit(pg.Rect((0, 0), size))


def game_event(event: pg.event.Event, viewport: pg.Rect) -> pg.event.Event:
    """Convert a mouse position in the window to a point in the game."""
    if event.type not in (pg.MOUSEMOTION, pg.MOUSEBUTTONDOWN, pg.MOUSEBUTTONUP):
        return event
    x, y = event.pos
    position = ((x - viewport.x) * WIDTH // max(1, viewport.width),
                (y - viewport.y) * HEIGHT // max(1, viewport.height))
    return pg.event.Event(event.type, {**event.dict, "pos": position})


def main() -> None:
    """Read input, update the game and draw each frame."""
    pg.init()
    try:
        window = pg.display.set_mode((WIDTH, HEIGHT), pg.RESIZABLE)
        screen = pg.Surface((WIDTH, HEIGHT)).convert()
        pg.display.set_caption("Peakbound")
        clock = pg.time.Clock()
        game = Game(WIDTH, HEIGHT)
        while game.running:
            dt = clock.tick(FPS) / 1000
            viewport = fit_viewport(window.get_size())
            for event in pg.event.get():
                game.handle_event(game_event(event, viewport))
                if not game.running:
                    break
            if not game.running:
                break
            game.update(dt, pg.key.get_pressed())
            game.draw(screen)
            if viewport.size != window.get_size():
                window.fill((13, 21, 28))
            frame = screen
            if viewport.size != screen.get_size():
                # Keep pixel art sharp and menu text easy to read.
                scale = pg.transform.scale if game.state == "playing" else pg.transform.smoothscale
                frame = scale(screen, viewport.size)
            window.blit(frame, viewport)
            pg.display.flip()
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
