# Lumen Archivos (`lumen-files`)

## Por qué
Un explorador de archivos propio de la suite: cómodo para el uso diario, con las funciones de Nautilus y el
aspecto de Lumen. Hoy las carpetas se abren con Thunar.

## Objetivos
- **Barra lateral solo de iconos:** Inicio, Recientes, carpetas del usuario (XDG), marcadores, Papelera y, tras un
  separador, discos y unidades extraíbles. El nombre sale al pasar el ratón. Clic derecho en un disco: abrir,
  montar, desmontar, expulsar. Arrastrar una carpeta a la barra crea un marcador; clic derecho lo quita.
- **Navegar:** pestañas, atrás/adelante/subir, ruta por segmentos clicables que se puede escribir (Ctrl+L), vista
  de iconos y de lista con zoom, archivos ocultos (Ctrl+H).
- **Ordenar:** por nombre, fecha de modificación, fecha de creación, tamaño o tipo, en ambos sentidos.
- **Agrupar:** por tipo, fecha (hoy, ayer, esta semana, este mes, antes) o tamaño, con encabezados plegables. Se
  combina con el orden y cada carpeta recuerda su ajuste.
- **Previsualizar:** miniaturas de imágenes, videos y PDF. La barra espaciadora abre el archivo en grande: las
  imágenes se amplían, los videos se reproducen (`mpv`) y las flechas pasan al siguiente.
- **Operar:** copiar, cortar, pegar, mover, renombrar (y en lote), crear carpeta y archivo, enlaces, arrastrar y
  soltar (también con otras aplicaciones), mover a la papelera, restaurar, vaciar, borrar definitivamente,
  deshacer y rehacer.
- **Encontrar y ver:** escribir para buscar por nombre en la carpeta y sus subcarpetas, propiedades y
  permisos, "abrir con" y aplicación por defecto, comprimir y extraer, abrir terminal aquí, usar como fondo.
- **Atajos:** los de Nautilus.
- **Aspecto:** colores del tema de Lumen; zona de archivos semitransparente (75 %, como el menú de inicio) con blur; barra lateral opaca
  de picom; el área de archivos, opaca. Sin compositor, todo opaco.
- Pasa a ser la aplicación por defecto para carpetas. Thunar queda instalado.

## Fuera de esta versión
Servidores de red (SMB, SFTP), etiquetas y favoritos con estrella, búsqueda
dentro del contenido, ser el selector de archivos de otras aplicaciones, dibujar el escritorio.

## Anti-objetivos
- Perder datos: nunca sobrescribir ni borrar sin preguntar; un movimiento interrumpido no borra el origen de lo
  que no se copió entero; "deshacer" no destruye archivos modificados después.
- Congelarse: la ventana responde mientras lista, copia, busca o genera miniaturas.

## Comportamiento
- Conflicto de nombres: reemplazar, omitir o conservar ambos, con "aplicar a todo". Las carpetas se fusionan.
- Operaciones largas: progreso, velocidad, cancelar; siguen aunque se cierre la ventana.
- Errores (permisos, disco lleno, unidad retirada): se dice qué archivo y por qué; reintentar, omitir o cancelar.
- Sin papelera en ese volumen: se avisa y se pide confirmación para borrar.

## Restricciones
- Python 3, GTK 3 y GObject, como el resto de la suite. Sin GTK 4.
- X11 es el objetivo que se prueba. Nada debe depender de Xlib.
- Colores desde `lumen_theme.theme()`. Se instala con meson, como `desktop/lumen-start.py.in`.
- Textos traducibles (`po/`), con español completo.
- Rama `feat/lumen-files`, desde `main`; no depende de `feat/lumen-settings`.

## Enfoques
- **1. Aplicación nueva en Python y GTK 3 (elegido).** Control total del aspecto, mismo estilo que la suite; hay
  que programar y probar cada operación.
- 2. Adaptar Thunar: rápido y fiable, pero no es propia ni admite esta barra.
- 3. Partir de Nautilus: todas las funciones, pero C y GTK 4, difícil de tematizar y de mantener.

## Cómo (decisiones mías)
- Gio/GVfs para listar, vigilar cambios, copiar, papelera, recientes y volúmenes; miniaturas estándar de
  freedesktop (tumbler, más `ffmpegthumbnailer` para video, que hay que instalar); comprimir y extraer con `7z`.
- Las operaciones de archivo y el deshacer van en un módulo sin interfaz, con pruebas unitarias sobre carpetas
  temporales; la interfaz, con `tests/files/run.sh` en Xvfb.
- Barra de título del gestor de ventanas, no una propia.
- Se construye por etapas, cada una utilizable: navegar, ordenar, agrupar y previsualizar; operar;
  buscar y lo demás; integración (por defecto).

## Precisiones tras la revisión (decisiones mías)
- **Por defecto:** se fija para tu usuario (`mimeapps.list`), también si ya apuntaba a Thunar; no se impone al
  resto del sistema. Deshacerlo es volver a elegir Thunar.
- **"Mostrar en carpeta"** de navegadores y otras aplicaciones también abre `lumen-files` y selecciona el archivo
  (`org.freedesktop.FileManager1`).
- **Reemplazar:** el archivo reemplazado va a la papelera, para que "deshacer" lo recupere. Donde no hay papelera,
  se avisa antes de reemplazar que no se podrá recuperar.
- El blur necesita una regla de picom para `lumen-files`, en el ejemplo del repo y en tu `picom.conf`. El
  menú de inicio translúcido está solo en lo instalado, no en esta rama.

## Queda a quien lo construya
Reparto en módulos, detalles de menús y diálogos, tamaños y márgenes.

## Añadidos tras probarlo (16-12-2026)

- La barra lateral encoge sus iconos cuando la ventana es baja.
- Cada carpeta del usuario lleva su icono; en Propiedades se le puede dar uno propio soltando una imagen.
- Soltar archivos sobre un sitio de la barra lateral los mueve (copia entre discos, como en la vista).
- Mantener archivos 3 s sobre una carpeta o un sitio lo abre; parpadea el último segundo, cada 50 ms.
- La ruta son migas en forma de «›», cada nivel un 5 % más oscuro.
