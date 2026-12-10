import pygame as pg

from game.game import Game


WIDTH = 1280
HEIGHT = 720
FPS = 60


def fit_viewport(size):
    return pg.Rect(0, 0, WIDTH, HEIGHT).fit(pg.Rect((0, 0), size))


def main():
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
                game.handle_event(event)
                if not game.running:
                    break
            if not game.running:
                break
            game.update(dt, pg.key.get_pressed())
            game.draw(screen)
            if viewport.size != window.get_size():
                window.fill((13, 21, 28))
            frame = screen if viewport.size == screen.get_size() else pg.transform.scale(screen, viewport.size)
            window.blit(frame, viewport)
            pg.display.flip()
    finally:
        pg.quit()


if __name__ == "__main__":
    main()
