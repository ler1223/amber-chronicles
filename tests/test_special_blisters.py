from deck import model as M


DATA = M.load()


def test_special_blister_info():
    assert M.BLISTER_INFO["tag"]["price"] == 120
    assert M.BLISTER_INFO["rare_only"]["price"] == 250
    assert M.BLISTER_INFO["legendary_only"]["price"] == 350
    assert M.BLISTER_INFO["legendary_only"]["cards"] == 1
    assert "tag" in M.SPECIAL_BLISTER_TIERS


def test_legendary_pack_opens_into_album():
    run = M.Run(data=DATA, seed=1, hero="pyro", difficulty="normal", milestone=5)
    assert run.add_blister("legendary_only")
    got = run.open_blister(tier="legendary_only")
    assert got is not None
    tier, cards = got
    assert tier == "legendary_only" and len(cards) == 1
    assert cards[0].rarity == 4 and cards[0] in run.album


def test_roll_tag_blister_explicit_tag():
    run = M.Run(data=DATA, seed=1, hero="pyro", difficulty="normal", milestone=3)
    cards = run.roll_tag_blister("fire")
    assert len(cards) == 3
    assert all("fire" in M.card_tag_ids(run.defs[c.cid]) for c in cards)
    assert run.blister_available("tag") is True


def test_legendary_opening_draws():
    import pygame
    from deck.game import DescentGame
    from deck.ui import BlisterOpeningScreen, BlisterScreen

    pygame.init()
    screen = pygame.display.set_mode((1280, 800))
    g = DescentGame(seed=1)
    g.save_settings = False
    g.profile = {"version": 1, "max_milestone": 5, "last_milestone": 5,
                 "wins": 0, "best_depth": 0}
    g.start_run("pyro", difficulty="normal", milestone=5)
    g.run.add_blister("legendary_only")
    screen_obj = BlisterScreen(g)
    screen_obj.open_pack(0)
    assert isinstance(g.scene, BlisterOpeningScreen)
    g.scene.stage, g.scene.index = "show", 0
    g.scene.draw(screen)
    assert len(g.scene.cards) == 1 and g.scene.cards[0].rarity == 4


def test_shop_draws_special_packs():
    import pygame
    from deck.game import DescentGame
    from deck.ui import ShopScreen

    pygame.init()
    screen = pygame.display.set_mode((1280, 800))
    g = DescentGame(seed=1)
    g.save_settings = False
    g.profile = {"version": 1, "max_milestone": 5, "last_milestone": 5,
                 "wins": 0, "best_depth": 0}
    g.start_run("pyro", difficulty="normal", milestone=5,
                focus={"kind": "tag", "value": "fire"})
    shop = ShopScreen(g)
    shop.draw(screen)
    assert len(shop.pack_rects) == 6


def test_buy_tag_pack_with_focus_opens_pack():
    from deck.game import DescentGame
    from deck.ui import BlisterOpeningScreen, ShopScreen

    g = DescentGame(seed=1)
    g.save_settings = False
    g.profile = {"version": 1, "max_milestone": 3, "last_milestone": 3,
                 "wins": 0, "best_depth": 0}
    g.start_run("pyro", difficulty="normal", milestone=3,
                focus={"kind": "tag", "value": "fire"})
    g.run.gold = 200
    before = len(g.run.album)
    shop = ShopScreen(g)
    assert shop.buy_tag_pack() is True
    assert isinstance(g.scene, BlisterOpeningScreen)
    assert g.run.gold == 80
    assert len(g.run.album) == before + 3


def test_buy_tag_pack_with_rarity_focus_chooses_tag():
    from deck.game import DescentGame
    from deck.ui import BlisterOpeningScreen, ChoiceScreen, ShopScreen

    g = DescentGame(seed=1)
    g.save_settings = False
    g.profile = {"version": 1, "max_milestone": 3, "last_milestone": 3,
                 "wins": 0, "best_depth": 0}
    g.start_run("pyro", difficulty="normal", milestone=3,
                focus={"kind": "rarity", "value": 3})
    g.run.gold = 200
    shop = ShopScreen(g)
    assert shop.buy_tag_pack() is True
    assert isinstance(g.scene, ChoiceScreen)
    tag = g.scene.options[0][2]
    g.scene.on_pick(tag)
    assert isinstance(g.scene, BlisterOpeningScreen)
    assert g.run.gold == 80


def test_shop_shows_specials_by_milestone():
    from deck.game import DescentGame
    from deck.ui import ShopScreen

    g = DescentGame(seed=1)
    g.save_settings = False
    g.profile = {"version": 1, "max_milestone": 5, "last_milestone": 5,
                 "wins": 0, "best_depth": 0}
    g.start_run("pyro", difficulty="normal", milestone=5,
                focus={"kind": "tag", "value": "fire"})
    shop = ShopScreen(g)
    tiers = [tier for tier, _ in shop.blisters]
    assert "tag" in tiers and "rare_only" in tiers and "legendary_only" in tiers
