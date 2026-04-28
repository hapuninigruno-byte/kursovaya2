from ursina import *
from ursina.prefabs.first_person_controller import FirstPersonController
import random
import math

# --- Инициализация на весь экран ---
app = Ursina(fullscreen=True)

window.antialiasing = 0     
window.vsync = False        
window.fps_counter.enabled = True
window.exit_button.visible = False
mouse.visible = False

# Стартовая сенса 16
mouse_sens = 16.0 
hits, misses = 0, 0
cross_size, cross_gap = 0.012, 0.004
mode_active = 'tracking'
is_paused = True
elapsed_time = 0

stats_text = Text(text='', position=(0, 0.48), origin=(0, 0), scale=1.5, color=color.white)
crosshair_parent = Entity(parent=camera.ui)

def update_ui():
    total = hits + misses
    acc = (hits / total * 100) if total > 0 else 100
    stats_text.text = f'HITS: {hits} | MISSES: {int(misses)} | ACC: {acc:.1f}%'

def draw_crosshair():
    for c in list(crosshair_parent.children): destroy(c)
    c_color, thick = color.lime, 0.0018
    for x in [-(cross_gap + cross_size/2), (cross_gap + cross_size/2)]:
        Entity(parent=crosshair_parent, model='quad', scale=(cross_size, thick), x=x, color=c_color)
    for y in [-(cross_gap + cross_size/2), (cross_gap + cross_size/2)]:
        Entity(parent=crosshair_parent, model='quad', scale=(thick, cross_size), y=y, color=c_color)

gun = Entity(parent=camera.ui, position=(0.55, -0.45), rotation=(8, -12, 0))
Entity(parent=gun, model='cube', scale=(0.07, 0.09, 0.5), position=(0,0.05,0), color=color.black)
Entity(parent=gun, model='cube', scale=(0.06, 0.22, 0.12), position=(0,-0.12,-0.12), rotation=(15,0,0), color=color.black)

def shoot_anim():
    gun.animate_position((0.55, -0.35), duration=0.04)
    gun.animate_rotation((25, -12, 0), duration=0.04)
    gun.animate_position((0.55, -0.45), duration=0.12, delay=0.05)
    gun.animate_rotation((8, -12, 0), duration=0.12, delay=0.05)

targets = []

class Target(Entity):
    def __init__(self, mode='tracking'):
        super().__init__()
        self.mode = mode
        self.max_hp, self.hp = 100, 100
        self.z, self.y = 25, random.uniform(3, 8)
        self.dir = 1 if random.random() > 0.5 else -1
        self.start_x = random.uniform(-18, 18)
        self.x, self.time_offset = self.start_x, random.uniform(0, 10)
        self.angle = random.uniform(-math.pi/2, math.pi/2)
        self.vel_y, self.gravity = 0, -60
        self.change_timer = 0
        self.hp_bar = None

        if mode == 'boss_tracking':
            self.model = 'sphere'
            self.color = color.azure
            self.scale = Vec3(0.6, 2.2, 0.6)
            self.collider = 'box'
            bg = Entity(parent=self, model='quad', color=color.black, scale=(1.5, 0.1, 1), 
                        position=(0, 0.65, 0), billboard=True)
            self.hp_bar = Entity(parent=bg, model='quad', color=color.green, scale=(0.9, 0.7, 1), 
                                position=(0, 0, -0.01))
        else:
            self.model = 'sphere'
            self.color = color.cyan
            self.scale = 0.6
            self.collider = 'sphere'
            if mode == 'long':
                bg = Entity(parent=self, model='quad', color=color.black, scale=(1.5, 0.2, 1), 
                            position=(0, 1.2, 0), billboard=True)
                self.hp_bar = Entity(parent=bg, model='quad', color=color.green, scale=(0.9, 0.7, 1), 
                                    position=(0, 0, -0.01))

    def update(self):
        if not self or is_paused: return
        
        if self.mode in ['long', 'boss_tracking']:
            if mouse.left and mouse.hovered_entity == self:
                dmg = (100/60) if self.mode == 'boss_tracking' else 150
                self.hp -= dmg * time.dt
                if self.hp_bar:
                    self.hp_bar.scale_x = (max(0, self.hp) / self.max_hp) * 0.9
                    self.hp_bar.x = (1 - (max(0, self.hp) / self.max_hp)) * -0.45
                if self.hp <= 0:
                    destroy_target(self)
                    return

        if self.mode == 'boss_tracking':
            self.change_timer -= time.dt
            if self.change_timer <= 0:
                self.dir *= -1
                self.change_timer = random.uniform(0.4, 1.8)
            self.angle += 0.45 * self.dir * time.dt
            self.x = math.sin(self.angle) * 16
            self.z = math.cos(self.angle) * 16 + 5
            v_speed = 1.1
            base_y = 5 + math.sin(elapsed_time * v_speed) * 3.0 
            extra_lift = math.sin(elapsed_time * 0.5) * 1.5
            self.y = max(2.5, base_y + extra_lift)
        
        elif self.mode == 'long':
            self.angle += 0.5 * self.dir * time.dt
            if abs(self.angle) > math.pi / 2:
                self.dir *= -1
                self.angle = (math.pi / 2) * (1 if self.angle > 0 else -1)
            self.x = math.sin(self.angle) * 24
            self.z = math.cos(self.angle) * 24

        elif self.mode == 'tracking':
            self.x += 12 * self.dir * time.dt
            if self.x > 22:
                self.x = 21.9
                self.dir = -1
            elif self.x < -22:
                self.x = -21.9
                self.dir = 1

        elif self.mode == 'micro':
            self.x = self.start_x + math.sin((elapsed_time + self.time_offset) * 10) * 3

        elif self.mode == 'bouncing':
            self.angle += 0.33 * self.dir * time.dt
            self.x, self.z = math.sin(self.angle)*24, math.cos(self.angle)*24
            self.vel_y += self.gravity * time.dt
            self.y += self.vel_y * time.dt
            if self.y <= 1.5:
                self.y = 1.5
                self.vel_y = 38

def destroy_target(t):
    global hits
    if t in targets:
        hits += 1
        update_ui()
        targets.remove(t)
        destroy(t)
        spawn_one()

def spawn_one():
    t = Target(mode_active)
    targets.append(t)

player = FirstPersonController(enabled=False)
player.cursor.scale = 0
player.smoothing = 0 

def start_game(m):
    global mode_active, is_paused, hits, misses, elapsed_time
    mode_active, is_paused, hits, misses, elapsed_time = m, False, 0, 0, 0
    menu.enabled = False
    for t in targets:
        if t: destroy(t)
    targets.clear()
    
    Entity(model='plane', scale=150, texture='white_cube', texture_scale=(50,50), color=color.gray, collider='box')
    for pos, sc in [((0,25,50),(150,50,1)),((0,25,-50),(150,50,1)),((50,25,0),(1,50,150)),((-50,25,0),(1,50,150))]:
        Entity(model='cube', position=pos, scale=sc, texture='white_cube', texture_scale=(30,10), color=color.dark_gray, collider='box')
    
    player.position, player.enabled, mouse.locked = (0,2,0), True, True
    player.mouse_sensitivity = Vec2(mouse_sens, mouse_sens)
    draw_crosshair()
    update_ui()
    
    cnt = {'boss_tracking':1, 'tracking':3, 'long':4, 'tapping':6, 'bouncing':8, 'micro':7}.get(m, 5)
    for _ in range(cnt):
        spawn_one()

def input(key):
    global misses, is_paused
    if key == 'escape':
        is_paused = not is_paused
        player.enabled = mouse.locked = not is_paused
        menu.enabled = is_paused
    
    if key == 'left mouse down' and player.enabled:
        shoot_anim()
        if mode_active not in ['long', 'boss_tracking']:
            if mouse.hovered_entity in targets:
                destroy_target(mouse.hovered_entity)
            else:
                misses += 1
                update_ui()

def update():
    global misses, elapsed_time
    if not is_paused:
        elapsed_time += time.dt
        if mouse.left and mode_active in ['long', 'boss_tracking']:
            if not (mouse.hovered_entity and mouse.hovered_entity in targets):
                misses += 15 * time.dt
                update_ui()

menu = Entity(parent=camera.ui)
Entity(parent=menu, model='quad', scale=(0.8, 1.4), color=color.black66)
s_sens = Slider(0.1, 30, default=mouse_sens, text='Sens', parent=menu, y=0.4)
def set_s():
    global mouse_sens
    mouse_sens = s_sens.value
    if player: player.mouse_sensitivity = Vec2(mouse_sens, mouse_sens)
s_sens.on_value_changed = set_s

modes = [
    ('TRACKING', 'tracking'), ('LONG TRACK (180)', 'long'), ('TAPPING', 'tapping'),
    ('BOUNCING', 'bouncing'), ('MICRO STRAFES', 'micro'), ('BOSS TRACKING (1 MIN)', 'boss_tracking')
]

for i, (name, m_id) in enumerate(modes):
    Button(name, y=0.15 - (i*0.07), scale=(0.4, 0.06), parent=menu, on_click=Func(start_game, m_id))

draw_crosshair()
app.run()
