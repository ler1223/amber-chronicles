"""Выбор героя и сборка стартовой колоды для Большой вылазки."""
from functools import lru_cache
from pathlib import Path
import pygame
from deck.screens.rendering import wide_layout
from ui import theme as T
from .panels import (Page, GroveInspector, GREEN, GOLD, PAPER, DIM, button, card_grid,
                     draw_face, frame, lines, pixel_target, draw_backdrop)
from .roster import NAMES


@lru_cache(maxsize=12)
def portrait(hero, size):
    path = Path(__file__).resolve().parents[1] / "assets/ui/hero_menu" / (hero+"-scene.png")
    img = pygame.image.load(str(path))
    factor = min(img.get_width()/size[0], img.get_height()/size[1])
    crop = pygame.Rect(0, 0, round(size[0]*factor), round(size[1]*factor))
    crop.center = img.get_rect().center
    return pygame.transform.scale(img.subsurface(crop), size)


class Gallery(Page):
    def __init__(self, game):
        super().__init__(game, "Лунная роща", "", list(NAMES))
        self.select(self.options.index(game.journey.hero))
        self.relayout(1280, 800)

    def relayout(self, width, height):
        self.mid = width//2
        step = min(420, (width-64)//4)
        self.tiles = [pygame.Rect(self.mid+(i-2)*step+6, 142, step-12, 392) for i in range(4)]
        self.CONFIRM = pygame.Rect(self.tiles[-1].right-255, 621, 239, 57)

    def hit(self, pos):
        if self.CONFIRM.collidepoint(pos):
            return "confirm"
        return next((i for i,r in enumerate(self.tiles) if r.collidepoint(pos)), None)

    def confirm(self):
        self.game.choose_hero(self.options[self.index])

    def handle(self, ev):
        if hasattr(ev, "pos"):
            self.mouse = ev.pos
        if ev.type == pygame.KEYDOWN:
            if ev.key in (pygame.K_RETURN, pygame.K_KP_ENTER, pygame.K_SPACE):
                self.confirm()
            elif ev.key in (pygame.K_LEFT, pygame.K_RIGHT, pygame.K_TAB):
                self.select((self.index + (-1 if ev.key == pygame.K_LEFT else 1))%4)
            elif pygame.K_1 <= ev.key <= pygame.K_4:
                self.select(ev.key-pygame.K_1)
        elif ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
            self.pressed_button = self.hit(ev.pos)
        elif ev.type == pygame.MOUSEBUTTONUP and ev.button == 1:
            key, self.pressed_button = self.pressed_button, None
            if key is not None and key == self.hit(ev.pos):
                if key == "confirm" or key == self.index:
                    self.confirm()
                else:
                    self.select(key)

    def draw(self, surf):
        self.relayout(*wide_layout(surf))
        draw_backdrop(surf, "swamp", camp=True)
        T.text(surf, self.title, (self.mid,55), 42, PAPER, True, center=True, shadow=True)
        T.text(surf, "Выбери героя вылазки", (self.mid,103), 21, GOLD, center=True)
        hot = self.hit(self.mouse)
        for i, (hero, tile) in enumerate(zip(self.options, self.tiles)):
            j = self.game.profiles[hero]
            r = tile.move(0, -9 if self.index == i else -4 if hot == i else 0)
            frame(surf, r)
            art = pygame.Rect(r.x+5,r.y+5,r.w-10,294)
            target, dest = pixel_target(surf,art)
            target.blit(portrait(hero,dest.size),dest)
            if self.index == i or hot == i:
                pygame.draw.rect(surf, GOLD if self.index==i else GREEN,r,2,6)
            T.text(surf,NAMES[hero],(r.centerx,r.y+325),25,GOLD if self.index==i else PAPER,True,center=True)
            progress = f"Школы {len(j.cleared & {1,2,3})}/3   ·   Рекорд вех {j.record}"
            if j.phase in ("battle","reward","draft","between"):
                progress = f"В пути   ·   Побед {j.run.fight}"
            T.text(surf,progress,(r.centerx,r.y+365),16,GREEN,center=True)
        j = self.game.profiles[self.options[self.index]]
        rect = pygame.Rect(self.tiles[0].x,558,self.tiles[-1].right-self.tiles[0].x,161)
        frame(surf,rect)
        T.text(surf,"   ·   ".join(s.theme for s in j.schools),(rect.x+22,580),21,GOLD,True)
        hero = j.data["heroes"]["heroes"][j.hero]
        lines(surf,hero.get("rule") or hero["about"],rect.x+22,623,rect.w-300,17,PAPER)
        button(surf,self.CONFIRM,"К герою · Enter",hot=="confirm",size=19)
        T.text(surf,"1–4   ·   Выбор героя      У каждого героя своё сохранение",(self.mid,759),16,DIM,center=True)


class Workshop(Page):
    def __init__(self, game, school, starter):
        super().__init__(game, "Стартовая колода", "", [])
        self.school, self.original = school, starter
        j = game.journey
        self.basic = set(j.data["heroes"]["heroes"][j.hero]["basic"].values())
        self.cards = {k: game.card(k) for k in j.catalogue()}
        self.deck = list(starter or j.trails[-1].starter)
        self.filters = [("Все", list(self.cards))]
        self.filters.extend((s.theme, [k for k in s.cards if k in self.cards]) for s in j.schools)
        self.filters.append(("Нейтральные", j.data["cards"]["neutral"]))
        self.group = self.page = 0
        self.message = ""
        self.relayout(1280,800)

    def relayout(self, width, height):
        self.width = width
        self.controls = {"back": (pygame.Rect(28,20,150,42),"Назад · Esc"),
                         "clear": (pygame.Rect(28,506,160,40),"Убрать все"),
                         "reset": (pygame.Rect(201,506,175,40),"Базовая колода"),
                         "done": (pygame.Rect(width-270,735,240,48),"К блистеру · Enter"),
                         "prev": (pygame.Rect(width-297,20,72,42),"‹"),
                         "next": (pygame.Rect(width-100,20,72,42),"›")}
        w = (width-56)//5
        for i,(name,_) in enumerate(self.filters):
            self.controls[i] = pygame.Rect(28+i*w,78,w-5,38),name
        self.count = max(1,(width-56)//124)*2

    def pages(self):
        return max(1,(len(self.filters[self.group][1])+self.count-1)//self.count)

    def faces(self):
        self.page = min(self.page,self.pages()-1)
        start = self.page*self.count
        pool = self.filters[self.group][1][start:start+self.count]
        for r,k in card_grid(pool,pygame.Rect(28,124,self.width-56,365)):
            yield r, ("add",k), self.cards[k]
        for r,i in card_grid(list(range(len(self.deck))),pygame.Rect(28,552,self.width-56,169),110):
            yield r, ("remove",i), self.cards[self.deck[i]]

    def hit(self, pos):
        for key,(r,_) in self.controls.items():
            if r.collidepoint(pos):
                return key
        return next((key for r,key,_ in self.faces() if r.collidepoint(pos)),None)

    def inspect(self):
        for r,_,card in self.faces():
            if r.collidepoint(self.mouse):
                self.reading = GroveInspector(self.game,card)
                self.cancel_pointer()
                return

    def activate(self, key):
        self.message = ""
        if isinstance(key, int):
            self.group, self.page = key, 0
        elif key in ("next","prev"):
            self.page = (self.page + (1 if key=="next" else -1)) % self.pages()
        elif key == "clear":
            self.deck.clear()
        elif key == "reset":
            self.deck = list(self.game.journey.trails[-1].starter)
        elif key in ("done","back"):
            if key == "done" and len(self.deck)!=10:
                self.message = "Нужно ровно 10 карт"
                return
            self.game.choose_school(starter=tuple(self.deck) if key=="done" else self.original)
            self.game.scene.select(self.school)
        elif key and key[0]=="remove":
            self.deck.pop(key[1])
        elif key and key[0]=="add":
            cid = key[1]
            if len(self.deck)>=10:
                self.message = "Сначала убери карту из нижнего ряда"
            elif self.deck.count(cid)>=(2 if cid in self.basic else 1):
                self.message = "Лимит копий этой карты"
            else:
                self.deck.append(cid)

    def handle(self, ev):
        if self.reading:
            return super().handle(ev)
        if hasattr(ev,"pos"):
            self.mouse = ev.pos
        if ev.type==pygame.KEYDOWN:
            if ev.key in (pygame.K_LSHIFT,pygame.K_RSHIFT):
                self.inspect()
            else:
                self.activate({pygame.K_LEFT:"prev",pygame.K_RIGHT:"next",pygame.K_ESCAPE:"back",
                               pygame.K_RETURN:"done",pygame.K_KP_ENTER:"done"}.get(ev.key))
        elif ev.type==pygame.MOUSEWHEEL:
            self.cancel_pointer()
            self.activate("next" if ev.y<0 else "prev")
        elif ev.type==pygame.MOUSEBUTTONDOWN:
            if ev.button==3:
                self.inspect()
            elif ev.button==1:
                self.pressed_button = self.hit(ev.pos)
        elif ev.type==pygame.MOUSEBUTTONUP and ev.button==1:
            key,self.pressed_button = self.pressed_button,None
            if key is not None and key==self.hit(ev.pos):
                self.activate(key)

    def draw(self,surf):
        self.relayout(*wide_layout(surf))
        draw_backdrop(surf,self.game.journey.chapter,camp=True)
        hot = self.hit(self.mouse)
        T.text(surf,self.title+" · "+NAMES[self.game.journey.hero],(200,24),25,PAPER,True)
        T.text(surf,f"{self.page+1} / {self.pages()}",(self.width-162,40),19,GOLD,center=True)
        frame(surf,pygame.Rect(18,496,self.width-36,232))
        for key,(r,label) in self.controls.items():
            button(surf,r,label,key==hot or key==self.group,on=key!="done" or len(self.deck)==10)
        T.text(surf,f"Колода  {len(self.deck)} / 10",(400,512),21,GOLD,True)
        T.text(surf,self.message or "Клик сверху добавляет карту, снизу убирает",(610,516),17,PAPER)
        for r,key,card in self.faces():
            draw_face(surf,r,card)
            if key==hot:
                pygame.draw.rect(surf,GOLD,r.inflate(4,4),2)
            if key[0]=="add" and key[1] in self.deck:
                button(surf,pygame.Rect(r.right-31,r.y+2,29,28),str(self.deck.count(key[1])),True)
        T.text(surf,"Shift или ПКМ · осмотр     Колесо · страницы     Базовые карты до 2 копий, остальные по 1",
               (178,750),15,PAPER)
        if self.reading:
            self.reading.draw(surf,self.mouse)
