"""Блистеры: три карты, шансы редкости, гарантии, альбом и колода без максимума."""
import os
import sys

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from deck import model as M  # noqa: E402

DATA = M.load()


def run(seed=1, hero="merc"):
    return M.Run(data=DATA, seed=seed, hero=hero, difficulty="normal")


def test_blister_tiers_prices_and_odds():
    assert M.BLISTER_TIERS == ("basic", "rare", "epic")
    assert [M.BLISTER_INFO[t]["price"] for t in M.BLISTER_TIERS] == [50, 100, 200]
    assert M.blister_odds_text("basic") == "Обычная 70% · Необычная 25% · Редкая 5%"
    assert "редкая+" in M.blister_guarantee_text("rare")
    assert "редкая+" in M.blister_guarantee_text("epic")
    assert "необычная+" in M.blister_guarantee_text("epic")


def test_every_blister_has_three_distinct_cards_from_the_hero_pool():
    for hero in ("merc", "hunter", "pyro", "priest", "elf"):
        for tier in M.BLISTER_TIERS:
            for seed in range(12):
                r = run(seed, hero)
                cards = r.roll_blister(tier)
                assert len(cards) == 3
                assert len({c.cid for c in cards}) == 3
                assert all(c.category in ("hero", "neutral") for c in cards)
                assert all(1 <= c.rarity <= 4 for c in cards)


def test_guarantees_replace_the_weakest_card():
    for tier, thresholds in (("basic", (2,)), ("rare", (3,)), ("epic", (3, 2))):
        for seed in range(80):
            cards = run(seed).roll_blister(tier)
            for need, threshold in enumerate(thresholds):        # каждая гарантия — отдельная карта
                got = sum(c.rarity >= threshold for c in cards)
                assert got > need, (tier, seed, [(c.name, c.rarity) for c in cards])


def test_unique_cards_do_not_repeat_in_the_album():
    r = run()
    unique = next(cid for cid, d in r.defs.items()
                  if d.get("deck_unique") and d.get("category") == "neutral")
    r.album.append(M.Card(unique, r.defs))
    assert unique not in r.blister_pool()


def test_open_blister_goes_to_album_not_deck():
    r = run()
    deck = list(r.deck)
    r.add_blister("basic")
    assert r.blisters == ["basic"]
    got = r.open_blister(0)
    assert got is not None
    tier, cards = got
    assert tier == "basic" and len(cards) == 3
    assert r.blisters == []
    assert r.deck == deck
    assert all(c in r.album for c in cards)


def test_blister_opening_stage_draws():
    """Верхняя полоса не должна оставаться на старой высоте, пока корпус уезжает вниз."""
    import pygame
    from deck.game import DescentGame
    from deck.ui import BlisterOpeningScreen
    from tests.test_expedition_ui import SCREEN

    g = DescentGame(seed=1)
    g.save_settings = False
    g.start_run("merc", difficulty="normal")
    op = BlisterOpeningScreen(g, "rare", g.run.roll_blister("rare"))
    op.stage, op.tear, op.t = "opening", 1.0, .22
    op.draw(SCREEN)


def test_deck_minimum_and_no_maximum():
    r = run()
    assert len(r.deck) == M.MIN_DECK
    assert not r.remove_from_deck(r.deck[0])            # ниже минимума нельзя
    extra = [M.Card("strike", r.defs) for _ in range(3)]
    r.album.extend(extra)
    assert all(r.add_to_deck(c) for c in extra)
    assert len(r.deck) == M.MIN_DECK + 3
    assert r.remove_from_deck(extra[0])
    assert len(r.deck) == M.MIN_DECK + 2


def test_unique_card_can_enter_deck_only_once():
    r = run()
    unique = next(cid for cid, d in r.defs.items()
                  if d.get("deck_unique") and d.get("category") == "neutral")
    one = M.Card(unique, r.defs)
    two = M.Card(unique, r.defs)
    r.album += [one, two]
    assert r.add_to_deck(one)
    assert not r.add_to_deck(two)


def test_only_one_tag_card_also_enters_deck_once_and_leaves_blisters():
    r = run()
    unique = next(cid for cid in r.blister_pool()
                  if r.defs[cid].get("unique") and not r.defs[cid].get("deck_unique"))
    one = M.Card(unique, r.defs)
    two = M.Card(unique, r.defs)
    assert unique in r.blister_pool()
    r.album += [one, two]
    assert r.add_to_deck(one)
    assert not r.add_to_deck(two)
    assert unique not in r.blister_pool()


def test_insight_is_rarer_but_still_guaranteed_at_twenty():
    assert M.INSIGHT_CHANCE == 0.015
    assert M.INSIGHT_PITY == 20


def test_take_adds_to_album_in_normal_mode():
    r = run()
    card = M.Card("lunge", r.defs)
    n = len(r.deck)
    assert r.take(card)
    assert card in r.album and len(r.deck) == n


def test_normal_shop_and_album_screens():
    import pygame
    from deck.game import DescentGame
    from deck.ui import AlbumScreen, BlisterScreen, ShopScreen

    pygame.init()
    pygame.display.set_mode((1280, 800))
    game = DescentGame(seed=3)
    game.start_run(hero="merc", difficulty="normal")
    game.run.gold = 500
    surf = pygame.Surface((1280, 800))

    shop = ShopScreen(game)
    shop.draw(surf)
    assert shop.buy_blister("basic")
    assert game.run.blisters == ["basic"]
    assert not shop.buy_blister("basic")                 # по одному блистеру за визит
    shop.draw(surf)

    assert game.run.open_blister(0) is not None
    game.scene = AlbumScreen(game, game.scene)
    game.scene.draw(surf)
    card = next(c for c in game.scene.available() if c not in game.run.deck)
    game.scene.search = card.name
    game.scene.draw(surf)
    rect = next(r for r, c in game.scene.album_rects if c is card)
    assert rect.w >= 150                                      # карты крупнее, текст читается
    game.scene.mouse = rect.center
    game.scene.draw(surf)
    assert game.scene.preview_card is card
    n = len(game.run.deck)
    game.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center))
    assert card in game.run.deck and len(game.run.deck) == n + 1
    game.scene.draw(surf)
    assert game.scene.deck_rects and game.scene.deck_rects[0][0].w >= 240
    row = next(r for r, cards, rep in game.scene.deck_groups if rep.cid == card.cid)
    n = len(game.run.deck)
    game.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=row.center))
    assert len(game.run.deck) == n - 1                       # строка колоды убирает одну копию
    game.scene.draw(surf)
    game.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                         pos=game.scene.presets_rect.center))
    game.scene.draw(surf)
    save_rect = next(r for r, action, slot in game.scene.preset_rects
                     if action == "save" and slot == "a")
    game.scene.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=save_rect.center))
    assert game.run.deck_presets["a"]
    free = game.scene.available()
    if free:
        probe = free[0]
        game.scene.search = probe.name[:3]
        assert all(probe.name[:3].lower() in c.name.lower() or
                   any(probe.name[:3].lower() in M.tag_label(t).lower() for t in c.tag_ids)
                   for c in game.scene.available())

    game.run.add_blister("rare")
    packs = BlisterScreen(game, game.scene)
    packs.draw(surf)
    assert packs.rects
    packs.open_pack(0)
    opening = game.scene
    assert not game.run.blisters and len(game.run.album) >= n + 4
    opening.stage, opening.t = "show", .3
    opening.draw(surf)
    for _ in range(3):
        opening.handle(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1,
                                         pos=opening.card_rect.center))
        opening.update(.3)
        opening.update(.3)
        opening.draw(surf)
    assert opening.stage == "done" and len(opening.collected) == 3


def test_opening_without_optional_art_on_wide_canvas(monkeypatch, tmp_path):
    import pygame
    from deck import blister_art, gfx
    from deck.game import DescentGame
    from deck.ui import BlisterScreen

    pygame.init()
    pygame.display.set_mode((1, 1))
    monkeypatch.setattr(blister_art, "DIR", tmp_path)
    # Чистый каталог должен использоваться даже после прогрева обычных экранов.
    for name in ("source", "scaled", "table", "card_back"):
        monkeypatch.setattr(blister_art, name, getattr(blister_art, name).__wrapped__)
    game = DescentGame(seed=8)
    monkeypatch.setattr(game, "autosave", lambda: None)
    game.start_run(hero="merc", difficulty="normal")
    game.run.add_blister("epic")
    packs = BlisterScreen(game)
    canvas = gfx.Canvas(pygame.Surface((1920, 900)))

    def click(rect):
        return pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=rect.center)

    with gfx.native(canvas):
        packs.draw(canvas)
        packs.handle(click(packs.rects[0][0]))
        opening = game.scene
        opening.draw(canvas)
        opening.handle(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE))
        opening.update(.56)
        opening.draw(canvas)
        opening.update(.3)
        assert opening.stage == "show"
        assert [c.rarity for c in opening.cards] == sorted(c.rarity for c in opening.cards)
        for i in range(3):
            opening.draw(canvas)
            opening.handle(click(opening.card_rect))
            assert opening.stage == "show" and opening.index == i
            opening.update(.31)
            opening.draw(canvas)
            opening.handle(click(opening.card_rect))
            opening.handle(click(opening.card_rect))
            opening.update(.27)
        opening.draw(canvas)
        assert opening.stage == "done" and opening.collected == opening.cards
        assert canvas.get_rect().contains(opening.done_rect)


def test_foil_tear_tracks_drag_and_resumes_from_either_side(monkeypatch):
    import pygame
    from deck import blister_art
    from deck.game import DescentGame
    from deck.ui import BlisterOpeningScreen

    pygame.init()
    screen = pygame.display.set_mode((1280, 800))
    game = DescentGame(seed=8)
    game.start_run(hero="merc", difficulty="normal")
    cards = game.run.roll_blister("rare")
    light = []
    draw_light = blister_art.draw_seam_light

    def record_light(surf, pack, rarity, color, progress, direction, release):
        light.append((rarity, progress, direction, release))
        draw_light(surf, pack, rarity, color, progress, direction, release)

    monkeypatch.setattr(blister_art, "draw_seam_light", record_light)
    rarity = max(card.rarity for card in cards)
    for direction in (1, -1):
        opening = BlisterOpeningScreen(game, "rare", cards)
        opening.draw(screen)
        r = opening.pack_rect
        x = r.left + 5 if direction == 1 else r.right - 5
        y = r.top + 28

        def pointer(kind, pos):
            opening.handle(pygame.event.Event(kind, pos=pos, button=1))

        pointer(pygame.MOUSEBUTTONDOWN, r.center)
        pointer(pygame.MOUSEMOTION, (x, y))
        assert opening.tear == 0
        pointer(pygame.MOUSEBUTTONDOWN, (x, y))
        mid = (x + direction * r.w // 2, y)
        pointer(pygame.MOUSEMOTION, mid)
        assert opening.stage == "closed" and .4 < opening.tear < .6
        pointer(pygame.MOUSEBUTTONUP, mid)
        held = opening.tear
        far = (x + direction * r.w, y)
        pointer(pygame.MOUSEMOTION, far)
        opening.update(1)
        opening.draw(screen)
        assert opening.stage == "closed" and opening.tear == held
        assert light[-1] == (rarity, held, direction, 0)
        pointer(pygame.MOUSEBUTTONDOWN, mid)
        pointer(pygame.MOUSEBUTTONUP, far)
        assert opening.stage == "opening"
        opening.update(.1)
        opening.draw(screen)
        assert light[-1][:3] == (rarity, 1, direction)
        assert 0 < light[-1][3] < 1
        opening.update(.5)
        assert opening.stage == "show" and opening.index == 0
