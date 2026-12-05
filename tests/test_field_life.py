import pygame

from ui.field_life import FieldLife


def test_field_layer_redraws_overlapping_plants_after_a_frame_change():
    pygame.init()
    life = FieldLife(seed=1)
    life.ready = True
    life.t = 0.0
    opaque = pygame.Surface((40, 60), pygame.SRCALPHA)
    clear = pygame.Surface((40, 60), pygame.SRCALPHA)
    blue = pygame.Surface((40, 60), pygame.SRCALPHA)
    opaque.fill((220, 90, 70, 255))
    blue.fill((80, 160, 240, 255))
    a_frames = [opaque.copy() for _ in range(7)]
    a_frames[4] = opaque
    a_frames[2] = clear
    b_frames = [blue for _ in range(7)]
    life._plant_proj = [
        (100.0, a_frames, 50.0, 100.0, 1.5708, 0.0, False),
        (100.0, b_frames, 60.0, 100.0, 0.0, 0.0, False),
    ]
    life._field_layer = None
    life._field_layer_size = None
    life._field_pose = [None, None]
    life._field_rect = [None, None]

    layer = life.field_layer((200, 200))
    assert layer.get_at((70, 70))[:3] == (80, 160, 240)

    life.t = 3.141592653589793 / 1.6                   # у первой травинки кадр меняется, у второй — нет
    layer = life.field_layer((200, 200))
    assert layer.get_at((70, 70))[3] > 0
    assert layer.get_at((70, 70))[:3] == (80, 160, 240)
