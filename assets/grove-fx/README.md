# Эффекты «Спуска»

В режиме F3 игра загружает два атласа RGBA по 16 кадров. В первом ряду кадры 1–4, размер кадра 192 × 192. В пиксельном режиме атласы не нужны.

Геометрия взята из [Rock 07](https://polyhaven.com/a/rock_07) и [Rock 09](https://polyhaven.com/a/rock_09) от Poly Haven под [CC0](https://polyhaven.com/license). Материалы, освещение, анимация и рендер созданы для игры в Blender 4.5 Cycles. Внешние текстуры не используются.

В рабочей папке `previews/grove-blender` лежат исходные модели, сцены и скрипт. Команды для повторной сборки из корня проекта в PowerShell

```powershell
blender --background --factory-startup --python previews/grove-blender/bake.py
ffmpeg -y -framerate 30 -start_number 1 -i previews/grove-blender/break-%04d.png -vf tile=4x4 -frames:v 1 assets/grove-fx/break.png
ffmpeg -y -framerate 30 -start_number 1 -i previews/grove-blender/meteor-%04d.png -vf tile=4x4 -frames:v 1 assets/grove-fx/meteor.png
```
