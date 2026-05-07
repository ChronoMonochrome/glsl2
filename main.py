import sys
import numpy as np

import OpenGL
OpenGL.USE_ACCELERATE = False
import OpenGL.GL as gl

from PyQt6.QtWidgets import QApplication, QMainWindow
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QSurfaceFormat, QMatrix4x4
from PyQt6.QtOpenGL import QOpenGLShaderProgram, QOpenGLShader
from PyQt6.QtOpenGLWidgets import QOpenGLWidget

# --- Шейдеры ---
VERTEX_SHADER = """
#version 330 core
layout (location = 0) in vec2 position;
layout (location = 1) in vec3 color;
layout (location = 2) in vec2 uv; // Локальные координаты внутри светодиода

uniform mat4 projection;

out vec3 fragColor;
out vec2 fragUV;

void main() {
    gl_Position = projection * vec4(position, 0.0, 1.0);
    fragColor = color;
    fragUV = uv;
}
"""

FRAGMENT_SHADER = """
#version 330 core
in vec3 fragColor;
in vec2 fragUV;
out vec4 outColor;

uniform bool isPoint;

void main() {
    if (isPoint) {
        // Рисуем круг: расстояние от центра (0.5, 0.5)
        float dist = distance(fragUV, vec2(0.5, 0.5));
        if (dist > 0.5) {
            discard; // Отсекаем углы квадрата, делая его кругом
        }
        // Небольшой градиент для объема
        float alpha = smoothstep(0.5, 0.4, dist);
        outColor = vec4(fragColor, alpha);
    } else {
        outColor = vec4(fragColor, 1.0);
    }
}
"""

class EditorView(QOpenGLWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.scale_val = 1.0
        self.offset = QPointF(250, 100)
        self.led_size = 14.0 # Реальный размер светодиода в пикселях
        self.bg_color = (0.05, 0.05, 0.05)

        self._generate_skeleton_data()

    def _generate_skeleton_data(self):
        """ Генерирует вершины для черепа и линий """
        self.led_vertices = []
        self.line_vertices = []

        step = 22
        skull_leds = []

        # 1. Генерируем форму черепа
        for r in range(14):
            for c in range(16):
                # Логика формы черепа (глаза, челюсть)
                is_eye = (r in [4, 5]) and (c in [4, 5, 10, 11])
                is_jaw = (r > 9) and (c < 5 or c > 10)
                is_top = (r == 0) and (c < 3 or c > 12)

                if not (is_eye or is_jaw or is_top):
                    x, y = c * step, r * step
                    skull_leds.append((x, y))
                    self._add_quad(x, y, self.led_size, (0.7, 0.7, 0.7))

        # 2. Порты (источники питания)
        ports = [(-100, -50), (150, 450), (450, 300)]
        for p in ports:
            self._add_quad(p[0], p[1], 18.0, (0.0, 0.6, 1.0))

        # 3. Соединительные линии
        if skull_leds:
            self._add_line(ports[0], skull_leds[10], (0.0, 0.5, 0.9))
            self._add_line(ports[1], skull_leds[-10], (0.0, 0.5, 0.9))
            self._add_line(ports[2], skull_leds[-1], (0.0, 0.5, 0.9))

    def _add_quad(self, x, y, size, color):
        """ Создает 2 треугольника (квадрат) для одного светодиода """
        s = size / 2.0
        r, g, b = color
        # Вершины: PosX, PosY, R, G, B, U, V
        # Квадрат состоит из 6 вершин (2 треугольника)
        quad = [
            x-s, y-s, r, g, b, 0, 0,
            x+s, y-s, r, g, b, 1, 0,
            x+s, y+s, r, g, b, 1, 1,

            x-s, y-s, r, g, b, 0, 0,
            x+s, y+s, r, g, b, 1, 1,
            x-s, y+s, r, g, b, 0, 1
        ]
        self.led_vertices.extend(quad)

    def _add_line(self, p1, p2, color):
        r, g, b = color
        self.line_vertices.extend([p1[0], p1[1], r, g, b, 0, 0])
        self.line_vertices.extend([p2[0], p2[1], r, g, b, 0, 0])

    def initializeGL(self):
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)

        self.program = QOpenGLShaderProgram()
        self.program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Vertex, VERTEX_SHADER)
        self.program.addShaderFromSourceCode(QOpenGLShader.ShaderTypeBit.Fragment, FRAGMENT_SHADER)
        self.program.link()

        self.vao = gl.glGenVertexArrays(1)
        self.vbo = gl.glGenBuffers(1)

    def paintGL(self):
        gl.glClearColor(*self.bg_color, 1.0)
        gl.glClear(gl.GL_COLOR_BUFFER_BIT)

        self.program.bind()
        gl.glBindVertexArray(self.vao)

        proj = QMatrix4x4()
        proj.ortho(0, self.width(), self.height(), 0, -1, 1)
        proj.translate(self.offset.x(), self.offset.y(), 0)
        proj.scale(self.scale_val, self.scale_val, 1.0)
        self.program.setUniformValue("projection", proj)

        # --- 1. Рисуем линии ---
        if self.line_vertices:
            data = np.array(self.line_vertices, dtype=np.float32)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.vbo)
            gl.glBufferData(gl.GL_ARRAY_BUFFER, data.nbytes, data, gl.GL_STATIC_DRAW)
            self._set_attributes()
            self.program.setUniformValue("isPoint", False)
            gl.glDrawArrays(gl.GL_LINES, 0, len(self.line_vertices) // 7)

        # --- 2. Рисуем светодиоды (как квады) ---
        if self.led_vertices:
            data = np.array(self.led_vertices, dtype=np.float32)
            gl.glBindBuffer(gl.GL_ARRAY_BUFFER, self.vbo)
            gl.glBufferData(gl.GL_ARRAY_BUFFER, data.nbytes, data, gl.GL_STATIC_DRAW)
            self._set_attributes()
            self.program.setUniformValue("isPoint", True)
            gl.glDrawArrays(gl.GL_TRIANGLES, 0, len(self.led_vertices) // 7)

        gl.glBindVertexArray(0)
        self.program.release()

    def _set_attributes(self):
        # Позиция (location 0)
        gl.glEnableVertexAttribArray(0)
        gl.glVertexAttribPointer(0, 2, gl.GL_FLOAT, gl.GL_FALSE, 28, None)
        # Цвет (location 1)
        gl.glEnableVertexAttribArray(1)
        gl.glVertexAttribPointer(1, 3, gl.GL_FLOAT, gl.GL_FALSE, 28, gl.ctypes.c_void_p(8))
        # UV (location 2)
        gl.glEnableVertexAttribArray(2)
        gl.glVertexAttribPointer(2, 2, gl.GL_FLOAT, gl.GL_FALSE, 28, gl.ctypes.c_void_p(20))

    def wheelEvent(self, event):
        self.scale_val *= 1.1 if event.angleDelta().y() > 0 else 0.9
        self.update()

    def mousePressEvent(self, event):
        self.last_pos = event.position()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.MouseButton.LeftButton:
            self.offset += event.position() - self.last_pos
            self.last_pos = event.position()
            self.update()

class SoulLightMapper(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Soul Light Mapper v0.7.5 (Quad Engine)")
        self.resize(1000, 700)
        self.view = EditorView()
        self.setCentralWidget(self.view)

if __name__ == "__main__":
    fmt = QSurfaceFormat()
    fmt.setVersion(3, 3)
    fmt.setProfile(QSurfaceFormat.OpenGLContextProfile.CoreProfile)
    fmt.setSamples(4)
    QSurfaceFormat.setDefaultFormat(fmt)

    app = QApplication(sys.argv)
    w = SoulLightMapper()
    w.show()
    sys.exit(app.exec())
