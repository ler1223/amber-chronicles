"""Индивидуальные пиксельные эффекты старого набора Эльфа в Роще."""

import math

import numpy as np

from ui.grove_spells import (
    AUTUMN_LEAF, MAPLE_LEAF, cell_point, debris, direction, earth, glyph,
    leaf_sprite, pixels, point, samples, stroke,
)

X = np.array((1., 0., 0.))
Z = np.array((0., 0., 1.))
UP = (0, 0, 1)

# Светлая кромка, полутон и тень задают материал в палитре частиц.
MASKS = {
    "crown": ("+.....#.....+", "##...###...##", ".#..##o##..#.", ".###+ooo+###.", "..+ooooooo+..", "..#########.."),
    "blade": ("........##", "......###+", "....####o.", "..####o...", "#.##o.....", ".#o.......", "o.#......."),
    "sight": ("...+++...", ".++...++.", ".+..#..+.", "##.###.##", ".+..#..+.", ".++...++.", "...+++..."),
    "mirror": ("...####...", "..#+ooo#..", ".#+ooo+o#.", "##ooo+oo##", ".#oo+ooo#.", "..#oooo#..", "...####..."),
    "bark": ("...##...", "..#oo#..", "..#o+#..", ".#o+oo#.", ".#oo+o#.", "..#oo#..", "...##..."),
    "bud": ("...++...", "..++#+..", ".+##o++.", ".+ooo+..", "..+oo...", "...o...."),
    "mushroom": ("..++++..", ".+##o#+.", "+#o###o+", "oooooooo", "...oo...", "...oo..."),
    "fang": (".....##.", "...###+.", "..##o+..", ".##o+...", ".#+.....", "++......"),
    "paw": (".+.+.+.", ".#.#.#.", ".......", "..###..", ".##o##.", ".ooooo."),
    "feather": (".......+", ".....++#", "...++oo+", ".++##+..", ".##+....", "++......"),
    "antler": ("+..+....+..+", "+..+....+..+", ".+++....+++.", "...+....+...", "...++..++...", "....+..+...."),
}


def radial(ps, center, radius, palette, count=11, *, force=.45, rise=.3, life=.42):
    """Источники по окружности, с выбросом наружу и падением под тяжестью."""
    for angle in np.linspace(0, math.tau, count, endpoint=False):
        x,y = math.cos(angle), math.sin(angle)
        debris(ps, center+(x*radius, y*radius, .065), (x*force, y*force, rise),
               palette, 3, spread=.28, life=life)


def polyline(ps, points, palette, **style):
    for a,b in zip(points, points[1:]):
        stroke(ps,a,b,palette,**style)


def crown_of_fae(view, start, end, event):
    ps = pixels(view)
    power = 1.35 if event.get("empowered") else 1
    def crown(t):
        center = start + Z*(.48 + .84*t)
        glyph(ps, center, X, MASKS["crown"], "light", pitch=.063*power)
        if t > .4:
            radial(ps, center, .27*power, "soul", 6, rise=.44, life=.27)
    samples(view, .40, crown, rate=26)
    return .29


def moon_edge(view, start, end, event):
    ps = pixels(view)
    def whet(t):
        center = start+(.38*math.cos(math.pi*t), .15, .41+.57*t)
        glyph(ps, center, X, MASKS["blade"], "steel", pitch=.083)
        if .25 < t < .7:
            debris(ps, center+.24*X, (1.3, .15, .55), "ice", 5, spread=.46, life=.38)
    samples(view, .30, whet)
    return .24


def moon_sight(view, start, end, event):
    ps = pixels(view)
    def focus(t):
        radius = .68-.49*t
        glyph(ps, end+Z*.67, X, MASKS["sight"], "spirit", pitch=radius*.23)
        for side in (-1, 1):
            stroke(ps, end+(radius*side,.03,.65), end+(radius*side*.62,.03,.65),
                   "ice", size=1.5)
    samples(view, .25, focus)
    return .22


def grove_echo(view, start, end, event):
    ps = pixels(view)
    for i, size in enumerate((.32,.68,1.08)):
        view.vfx.after(.095*i, lambda r=size: radial(ps, start, r, "soul", 18, force=.7, rise=.4))
    return .17


def soft_sleep(view, start, end, event):
    ps = pixels(view)
    drops = (end+(x,y,z) for x,y,z in ((-.37,.12,1.12),(.02,0,.92),(.42,-.19,1.25)))
    for i, drop in enumerate(drops):
        def fall(t, a=drop):
            p = a-Z*.66*t
            tip = p+Z*.11
            polyline(ps, [tip, p+(.10,0,0), p-Z*.12, p+(-.10,0,0), tip],
                     "ice", life=.085, size=1.25, pitch=.026)
        view.vfx.after(.065*i, lambda paint=fall: samples(view,.29,paint,rate=38))
    return .30


def forest_pact(view, start, end, event):
    ps = pixels(view)
    def canopy(t):
        for i in range(7):
            angle = i*math.tau/7-.45*t
            axis = np.array((math.cos(angle), math.sin(angle), 0.))
            root = start+axis*(.12+.87*t)
            stroke(ps,start+axis*.13,root+Z*.16,"stone",life=.17,size=1.45)
            leaf_sprite(ps, root+Z*(.25+.84*t), axis, .5*t, MAPLE_LEAF,
                        "nature", 1.14, life=.085)
    samples(view,.42,canopy,rate=31)
    return .32


def twoleaf(view, start, end, event):
    ps = pixels(view)
    def unfold(t):
        base = start + Z*(.19+.44*t)
        stroke(ps, start, base, "nature", life=.076)
        for side in (-1, 1):
            leaf_sprite(ps, base+(side*.38*t, 0, .13), X*side,
                        -.6+t, AUTUMN_LEAF, "nature" if side < 0 else "brass", .6+.60*t)
    samples(view,.28,unfold)
    return .22


def twin_stars(view, start, end, event):
    ps = pixels(view)
    wide = 1.5 if event.get("empowered") else 1
    def orbit(t):
        phase = math.tau*t
        for sign, palette in ((-1,"spirit"),(1,"light")):
            center = start + (sign*.53*math.cos(phase)*wide, sign*.25*math.sin(phase), .86+sign*.44*math.sin(phase))
            stroke(ps, center-X*.16*wide, center+X*.16*wide, palette, size=1.6)
            stroke(ps, center-Z*.22*wide, center+Z*.22*wide, palette, size=1.55)
    samples(view,.40,orbit)
    return .27


def symbiosis(view, start, end, event):
    ps = pixels(view)
    def weave(t):
        for sign, palette in ((-1,"nature"),(1,"light")):
            points = [start+(sign*.22*math.sin(z*12+t*6), sign*.25*math.cos(z*12+t*6), z)
                      for z in np.linspace(.09,.17+1.10*t,12)]
            polyline(ps,points,palette,life=.10,size=1.34)
    samples(view,.35,weave)
    return .25


def thorn_graft(view, start, end, event):
    ps = pixels(view)
    def splinters(t):
        for sign in (-1,1):
            root = start + (sign*.18, .07, .42)
            tip = root + (sign*.53*t, 0, .68*t)
            stroke(ps,root,tip,"stone",life=.13,size=1.6)
            stroke(ps,tip-Z*.15*t,tip+(.09*sign,0,.04),"brass",life=.10,size=1.3)
    samples(view,.28,splinters)
    return .23


def moon_moss(view, start, end, event):
    ps = pixels(view)
    for radius in (.18,.44,.74):
        view.vfx.after(radius*.22, lambda r=radius: radial(ps,start,r,"spirit",15,force=.16,rise=.19,life=.57))
    return .20


def parasite_flower(view, start, end, event):
    ps = pixels(view)
    def petals(t):
        base = start+Z*.50
        for i in range(5):
            a = i*math.tau/5
            petal = base+(math.cos(a)*t*.47,.11,math.sin(a)*t*.47)
            stroke(ps,base,petal,"poison",life=.12,size=1.4)
            leaf_sprite(ps,petal,X,.45*i,AUTUMN_LEAF,"petal",.58+t*.33,life=.066)
    samples(view,.31,petals,rate=38)
    return .25


def ancient_bark(view, start, end, event):
    ps = pixels(view)
    for i in range(5):
        center = start+(.42*math.cos(i*math.tau/5),.31*math.sin(i*math.tau/5),.19+.13*i)
        view.vfx.after(i*.046, lambda o=center: glyph(ps,o,X,MASKS["bark"],"stone",pitch=.085,life=.29))
    return .24


def mirror_carapace(view, start, end, event):
    ps = pixels(view)
    for i, palette in enumerate(("ice","glass","steel")):
        center = start+((i-1)*.43,.17,.60+.14*(i%2))
        view.vfx.after(.052*i, lambda o=center,p=palette: glyph(ps,o,X,MASKS["mirror"],p,pitch=.073,life=.25))
    return .19


def forest_rite(view, start, end, event):
    ps = pixels(view)
    vertices = [start+(.97*math.cos(i*math.tau/6),.97*math.sin(i*math.tau/6),.022) for i in range(6)]
    for i,p in enumerate(vertices):
        stroke(ps,p,vertices[(i+2)%6],"brass",life=.38,size=1.38)
        view.vfx.after(.046*i,lambda o=p: debris(ps,o,UP,"nature",10,spread=.32,life=.54))
    return .28


def ivy_graft(view, start, end, event):
    ps = pixels(view)
    def climb(t):
        angle = math.tau*1.65*t
        p = start+(.30*math.cos(angle),.30*math.sin(angle),.17+.86*t)
        stroke(ps,p,p+(-.09,.05,-.13),"nature",life=.20,size=1.4)
        leaf_sprite(ps,p,X,angle,AUTUMN_LEAF,"nature",.78,life=.13)
    samples(view,.39,climb)
    return .26


def power_graft(view, start, end, event):
    ps = pixels(view)
    for i in range(3):
        side = i-1
        node = start+(side*.26,.08,.54)
        tip = node+(side*.25,.07,.63)
        view.vfx.after(i*.065,lambda a=node,b=tip: stroke(ps,a,b,"fire",life=.24,size=1.7))
        view.vfx.after(i*.065,lambda b=tip: debris(ps,b,(.15,-.1,.94),"brass",15,spread=.74))
    return .25


def beast_roots(view, start, end, event):
    ps = pixels(view)
    def bramble(t):
        for i in range(6):
            a = i*math.tau/6
            axis = np.array((math.cos(a),math.sin(a),0.))
            p = start+axis*(.24+1.26*t)
            polyline(ps,[start+axis*.13,p-axis*.26+Z*.14,p+Z*.47],"nature",life=.17,size=1.45)
            glyph(ps,p+Z*.27,axis,MASKS["fang"],"bone",pitch=.055)
    samples(view,.36,bramble,rate=32)
    return .29


def beast_pack(view, start, end, event):
    ps = pixels(view)
    for i, side in enumerate((-1, 0, 1)):
        lane = start + (side*.78, .35, .02)
        view.vfx.after(.09*i, lambda p=lane: radial(ps,p,.28,"bone",9,force=1.35,rise=.65))
    return .28


def beast_whistle(view, start, end, event):
    ps = pixels(view)
    for i in range(4):
        x = i*.40
        center = start+(x,.12,.65)
        view.vfx.after(i*.052, lambda p=center,r=.09+i*.07:
                       radial(ps,p,r,"sound",7,force=.24,rise=.01,life=.29))
    return .19


def beast_spirit(view, start, end, event):
    ps = pixels(view)
    def guardian(t):
        center = start+Z*(.35+.76*t)
        glyph(ps,center,X,MASKS["paw"],"soul",pitch=.110+.040*t,life=.09)
        if t > .4:
            debris(ps,center,(0,0,.50),"spirit",5,spread=.61,life=.40)
    samples(view,.36,guardian,rate=36)
    return .30


def bear_guard(view, start, end, event):
    ps = pixels(view)
    for side in (-1,1):
        a = start+(side*.43,.08,.54)
        glyph(ps,a,X,MASKS["paw"],"stone",pitch=.106,life=.26)
    view.vfx.after(.12,lambda: radial(ps,start,.52,"brass",16,force=1.0,rise=.63))
    return .20


def break_link(view, start, end, event):
    ps = pixels(view)
    start = start+Z*.56
    end = end+Z*.56
    dist = np.linalg.norm(np.subtract(end,start))
    count = max(3,round(dist/.23))
    def snap(t):
        for i in range(count):
            s = (i+.5)/count
            if s > min(1.0, t*1.72):
                break
            gap = .34/count
            a = start*(1-s+gap)+end*(s-gap)
            b = start*(1-s-gap)+end*(s+gap)
            recoil = max(0,t-s*.58)*(.42 if i%2 else -.28)
            stroke(ps,a+Z*recoil,b+Z*recoil,"time",life=.07,size=1.38)
            if .56 < t < .80:
                debris(ps,b,(.30,0,recoil*3),"brass",2,spread=.32,life=.29)
    samples(view,.28,snap,rate=43)
    view.vfx.after(.28,lambda: debris(ps,end,(.15,-.15,1.10),"light",29,spread=.91))
    return .28


def bud_reaction(view, unit):
    ps = pixels(view)
    start = point(view,unit,.52)
    def open_bud(t):
        glyph(ps,start+Z*(.43*t),X,MASKS["bud"],"nature",pitch=.046+.049*t,life=.09)
        if t > .46:
            debris(ps,start+Z*(.43*t),(0,0,.76),"soul",4,spread=.58,life=.34)
    samples(view,.30,open_bud,rate=36)


def forge(form, palettes, pattern):
    """Оружие собирается из фрагментов собственной формы."""
    def build(view, start, end, event):
        ps = pixels(view)
        def forge_frame(t):
            phase = pattern(t)
            for i,(dx,z,angle) in enumerate(phase):
                pos = start+(dx,-.02,z)
                shape = np.array((math.cos(angle), math.sin(angle), 0.))
                glyph(ps,pos,shape,form,palettes[i%len(palettes)],pitch=.075)
            if t > .57:
                debris(ps,start+Z*.49,(0,0,.85),"fire",6,spread=.74)
        samples(view,.38,forge_frame,rate=38)
        return .30
    return build


def moon_scythe(t):
    return [(.49*math.cos(t*math.pi), .5+.40*math.sin(t*math.pi), .45+t*1.9)]


def light_shadow(t):
    return [((-1)**i*(.58-.38*t),.37+i*.34,(-1)**i*t*1.4) for i in (0,1)]


def dawn_blade(t):
    return [(0,.25+.77*t,-.55+t*.35)]


def storm_spear(t):
    return [(x*(1-t),.62+.19*math.sin(t*16+i),t*2.7+i*.15) for i,x in enumerate((-.65,.0,.65))]


CASTS = {
    "e_fae_crown": crown_of_fae, "e_moon_edge": moon_edge, "e_moon_sight": moon_sight,
    "e_grove_echo": grove_echo, "e_sleep": soft_sleep, "e_forest_pact": forest_pact, "e_twoleaf": twoleaf,
    "e_twin_stars": twin_stars, "e_symbiosis": symbiosis, "e_thorn_graft": thorn_graft,
    "e_moon_moss": moon_moss, "e_parasite_flower": parasite_flower, "e_ancient_bark": ancient_bark,
    "e_mirror_carapace": mirror_carapace, "e_forest_rite": forest_rite,
    "e_ivy_graft": ivy_graft, "e_power_graft": power_graft, "e_beast_roots": beast_roots,
    "e_beast_pack": beast_pack, "e_beast_whistle": beast_whistle,
    "e_beast_spirit": beast_spirit, "e_bear_guard": bear_guard,
    "e_link_break": break_link,
    "e_moon_scythe": forge(("..###..", ".#ooo+.", "+oo....", "..+....", "..o...."),("ice",),moon_scythe),
    "e_light_shadow": forge((".....##", "...###o", ".+###o.", "+#oo...", ".o....."),("light","shadow"),light_shadow),
    "e_dawn_blade": forge(MASKS["blade"],("light",),dawn_blade),
    "e_storm_spear": forge(("......+#", "....###+", "######o.", "..oo...."),("storm",),storm_spear),
}


def cast(view, event):
    start = point(view,event["unit"])
    end = point(view,event["target"]) if event["target"] else cell_point(event["center"])
    return CASTS[event["visual"]](view,start,end,event)


def thorn_seed(view, center, grown):
    ps = pixels(view)
    width = .77 if grown else .27
    for i in range(5):
        angle = i*math.tau/5
        branch = np.array((math.cos(angle),math.sin(angle),0.))
        p = center + branch*width
        points = [center, p-branch*.15+Z*.13, p+Z*(.50 if grown else .21)]
        view.vfx.after(.028*i,lambda path=points: polyline(ps,path,"brass",life=.21,size=1.45))
    earth(ps,center,26 if grown else 13)


def moon_flower(view, center, grown):
    ps = pixels(view)
    def bloom(t):
        for i in range(5):
            phi = i*math.tau/5
            axis = np.array((math.cos(phi), math.sin(phi), 0.))
            p = center+axis*(.39 if grown else .12)*t+Z*(.29+.17*t)
            leaf_sprite(ps,p,axis,-phi,MAPLE_LEAF,"ice",(.40 if grown else .32)+.37*t,life=.085)
    samples(view,.28,bloom,rate=42)


def world_tree(view, center, grown):
    ps = pixels(view)
    radius = 1.75 if grown else .61
    height = 1.84 if grown else .68
    def branches(t):
        for i in range(8):
            phi = i*math.tau/8
            axis = np.array((math.cos(phi), math.sin(phi), 0.))
            root = center + axis*(radius*t)
            stroke(ps,center+axis*.14,root,"stone",life=.25,pitch=.048,size=1.72)
            branch = center+axis*(radius*.52*t)+Z*(height*t)
            polyline(ps,[center+Z*(height*.37*t),branch-Z*.22,branch],"nature",life=.21,pitch=.051,size=1.74)
            if t > .25:
                debris(ps,branch,(*axis[:2],1.2),"soul" if grown else "nature",4,spread=.69,life=.68)
    samples(view,.57 if grown else .30,branches,rate=28)
    if grown:
        view.vfx.after(.43,lambda: radial(ps,center,1.3,"nature",26,force=1.1,rise=1.17,life=.65))
        view.vfx.screen_fx(shake=1.7)


def thorn_garden(view, center, grown):
    ps = pixels(view)
    radius = 1.0 if grown else .42
    for i in range(10):
        a = i*math.tau/10
        p = center+(radius*math.cos(a),radius*math.sin(a),.04)
        tip = p+(0,0,.47 if grown else .24)
        view.vfx.after((i%5)*.032,lambda b=p,e=tip: polyline(ps,[b,b+(.15,.03,.13),e],
                                                                "nature",life=.28,size=1.45))


def hunting_vine(view, center, grown):
    ps = pixels(view)
    def coil(t):
        angle=t*math.tau*1.1
        p = center+(.34*math.cos(angle),.34*math.sin(angle),.15+.67*t)
        stroke(ps,p,p+(-.14,.12,-.09),"nature",life=.15,size=1.7)
        if t > .64:
            glyph(ps,p,X,MASKS["fang"],"bone",pitch=.055 if grown else .040)
    samples(view,.32,coil)


def living_hedge(view, center, grown):
    ps = pixels(view)
    for i in range(5):
        p = center + (i*.20-.40,.1,.15+.04*(i%2))
        view.vfx.after(i*.04,lambda o=p: glyph(ps,o,X,MASKS["bark"],"nature",
                                                pitch=.078 if grown else .050,life=.29))


def glowing_moss(view, center, grown):
    ps = pixels(view)
    for i,r in enumerate((.13,.37,.59) if grown else (.10,.30)):
        view.vfx.after(.08*i,lambda radius=r: radial(ps,center,r,"light",15,force=.17,rise=.15,life=.52))


def mushroom_web(view, center, grown):
    ps = pixels(view)
    for i,(dx,dy) in enumerate(((-.33,.16),(.10,-.27),(.40,.16))):
        pos=center+(dx,dy,.16)
        def unfold(p=pos, drift=(dx,dy,.64)):
            glyph(ps,p,X,MASKS["mushroom"],"petal",pitch=.071,life=.27)
            if grown:
                debris(ps,p,drift,"gas",24,spread=.61,life=.54)
        view.vfx.after(i*.05,unfold)


def crusher_root(view, center, grown):
    ps = pixels(view)
    for i in range(4):
        side=(-1)**i
        pos=center+(side*.18,.12*i,.06)
        view.vfx.after(.065*i,lambda p=pos: earth(ps,p,27 if grown else 14))
        stroke(ps,center,pos+Z*(.61 if grown else .24),"stone",life=.26,size=1.65)


def grove_gift(view, center, grown):
    ps = pixels(view)
    def open_bud(t):
        p=center+Z*(.18+.63*t)
        glyph(ps,p,X,MASKS["bud"],"brass",pitch=.081)
        if grown and t > .42:
            debris(ps,p,(0,0,1.46),"light",5,spread=.75,life=.48)
    samples(view,.31,open_bud)


PLANTS = {
    "thorn_seed": thorn_seed, "moon_flower": moon_flower, "world_tree": world_tree, "thorn_garden": thorn_garden,
    "hunting_vine": hunting_vine, "living_hedge": living_hedge, "glowing_moss": glowing_moss,
    "mushroom_web": mushroom_web, "crusher_root": crusher_root, "grove_gift": grove_gift,
}


def wolf(view, center):
    ps = pixels(view)
    for i in range(3):
        pos = center+(i*.28-.55,(-1)**i*.14,.06)
        view.vfx.after(.054*i,lambda p=pos: glyph(ps,p,X,MASKS["paw"],"spirit",pitch=.055,life=.25))
    radial(ps,center,.35,"soul",8,force=.65,rise=.62)


def owl(view, center):
    ps = pixels(view)
    for i in range(8):
        side = (-1)**i
        pos = center+(.14*side*(i+1),.1,.69+.05*i)
        view.vfx.after(.03*i,lambda p=pos,s=side: glyph(ps,p,X*s,MASKS["feather"],"ice",pitch=.067,life=.24))


def snake(view, center):
    ps = pixels(view)
    def sidewind(t):
        point = center+(t-.72,.20*math.sin(t*math.tau*2),.07+.10*t)
        stroke(ps,point,point+(-.15,.06,.02),"poison",life=.18,size=1.66)
        if t > .64:
            glyph(ps,point+Z*.13,X,MASKS["fang"],"bone",pitch=.036)
    samples(view,.29,sidewind)


def deer(view, center):
    ps = pixels(view)
    def branches(t):
        glyph(ps,center+Z*(.56+.61*t),X,MASKS["antler"],"brass",pitch=.081,life=.10)
    samples(view,.29,branches)
    radial(ps,center,.43,"nature",12,force=.6,rise=.52)


def bear(view, center):
    ps = pixels(view)
    earth(ps,center,43)
    for i in (-1,1):
        glyph(ps,center+(.48*i,.18,.13),X,MASKS["paw"],"stone",pitch=.089,life=.26)
    view.vfx.after(.1,lambda: radial(ps,center,.69,"dust",15,force=1.16,rise=.56))


def boar(view, center):
    ps = pixels(view)
    for i in (-1,1):
        a = center+(-.80,.21*i,.04)
        b = center+(.51,.21*i,.12)
        stroke(ps,a,b,"dust",life=.36,size=2.1)
        glyph(ps,b,X,MASKS["fang"],"bone",pitch=.078,life=.22)
    debris(ps,center,(1.6,0,.56),"stone",27,spread=.93)


BEASTS = {"wolf": wolf, "owl": owl, "snake": snake, "deer": deer, "bear": bear, "boar": boar}


def species(view, unit, family, *, grown=False):
    key = getattr(unit, "plant_id" if family == "plant" else "beast", None)
    if family == "plant" and key in PLANTS:
        PLANTS[key](view,point(view,unit),grown)
        return True
    if family == "summon" and key in BEASTS:
        BEASTS[key](view,point(view,unit))
        return True
    return False


def linked_chain(view, unit, count):
    ps = pixels(view)
    start = point(view,unit)
    for i in range(min(count,5)):
        r = .46+i*.24
        view.vfx.after(i*.064,lambda radius=r: radial(ps,start,radius,"soul",16,force=.83,rise=.88,life=.37))


def assembled(view, unit, wildcard=False):
    ps = pixels(view)
    start = point(view,unit)
    def forge_flash():
        earth(ps,start,26)
        radial(ps,start,.38,"brass",16,force=1.43,rise=1.19)
        if wildcard:
            radial(ps,start,.61,"light",17,force=1.51,rise=1.48)
    view.vfx.after(.63,forge_flash)
