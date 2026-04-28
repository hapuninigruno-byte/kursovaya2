from ursina import *
import math

app = Ursina()

# --- Глобальные настройки ---
window.vsync = False
window.fps_counter.enabled = True
window.exit_button.visible = False
mouse.visible = False
mouse.locked = True

# Физика в стиле Source (CS)
GRAVITY = 25
MAX_SPEED = 12
ACCEL = 70
FRICTION = 5
AIR_ACCEL = 100
JUMP_FORCE = 10

class Player(Entity):
    def __init__(self):
        super().__init__(
            model='capsule', 
            color=color.azure, 
            scale=(1, 2, 1), 
            position=(0, 5, 0),
            collider='box'
        )
        self.visible = False # Скрываем саму капсулу, чтобы не мешала обзору
        
        self.camera_pivot = Entity(parent=self, y=1)
        camera.parent = self.camera_pivot
        camera.position = (0, 0, 0)
        camera.rotation = (0, 0, 0)
        camera.fov = 95
        
        self.velocity = Vec3(0, 0, 0)
        self.mouse_sensitivity = 100

    def update(self):
        # 1. Поворот камеры (Мышь)
        self.rotation_y += mouse.velocity[0] * self.mouse_sensitivity
        self.camera_pivot.rotation_x -= mouse.velocity[1] * self.mouse_sensitivity
        self.camera_pivot.rotation_x = clamp(self.camera_pivot.rotation_x, -89, 89)

        # 2. Определение направления движения
        move_input = Vec3(
            held_keys['d'] - held_keys['a'],
            0,
            held_keys['w'] - held_keys['s']
        ).normalized()
        
        # Вектор направления относительно взгляда игрока
        wish_dir = (self.forward * move_input.z + self.right * move_input.x)

        # 3. Проверка земли (Raycast под ноги)
        ground_hit = raycast(self.world_position + Vec3(0, 0.1, 0), self.down, distance=0.2, ignore=(self,))
        grounded = ground_hit.hit

        if grounded:
            self.velocity.y = 0
            # Трение (чтобы персонаж останавливался)
            speed = Vec3(self.velocity.x, 0, self.velocity.z).length()
            if speed > 0:
                drop = speed * FRICTION * time.dt
                self.velocity *= max(0, speed - drop) / speed
            
            # Ускорение на земле
            self.accelerate(wish_dir, MAX_SPEED, ACCEL)
            
            # Прыжок / Бхоп
            if held_keys['space']:
                self.velocity.y = JUMP_FORCE
        else:
            # Ускорение в воздухе (Стрейфы)
            self.accelerate(wish_dir, MAX_SPEED, AIR_ACCEL)
            self.velocity.y -= GRAVITY * time.dt

        # 4. Применение перемещения с коллизиями
        # Двигаем игрока вручную, проверяя стены
        move_step = self.velocity * time.dt
        
        # Коллизия по X
        if not raycast(self.world_position + Vec3(0, 0.5, 0), Vec3(move_step.x, 0, 0), distance=0.6, ignore=(self,)).hit:
            self.x += move_step.x
        # Коллизия по Z
        if not raycast(self.world_position + Vec3(0, 0.5, 0), Vec3(0, 0, move_step.z), distance=0.6, ignore=(self,)).hit:
            self.z += move_step.z
        # Коллизия по Y
        self.y += move_step.y
        if self.y < -10: # Если упал — респаун
            self.position = (0, 5, 0)
            self.velocity = Vec3(0, 0, 0)

    def accelerate(self, wish_dir, wish_speed, accel):
        current_speed = self.velocity.dot(wish_dir)
        add_speed = wish_speed - current_speed
        if add_speed <= 0: return
        accel_speed = accel * time.dt * wish_speed
        self.velocity += wish_dir * min(accel_speed, add_speed)

# --- Карта и Окружение ---
Sky(color=color.azure)
DirectionalLight(y=3, rotation=(45, 45, 45))

# Пол (KZ Лето)
Entity(model='plane', scale=100, color=color.green, collider='box')

# Платформы
for i in range(1, 15):
    Entity(
        model='cube', 
        color=color.orange, 
        scale=(3, 0.5, 3), 
        position=(math.sin(i)*8, i*1.8, i*7), 
        collider='box'
    )

player = Player()

def input(key):
    if key == 'escape': quit()
    if key == 'r': 
        player.position = (0, 5, 0)
        player.velocity = Vec3(0, 0, 0)

app.run()
