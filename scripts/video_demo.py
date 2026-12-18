# dice que video usa la demostracion segun DEXSERVATORIO_DEMO_ESCENA, lo leen iniciar_demo.bat e iniciar_demo.sh
# escribe la ruta en una linea, o el error en una linea y sale con 1 si el valor no sirve
import os
import sys

from config import settings


def main(environ=os.environ):
    try:
        _, path = settings.resolve_demo_video(environ)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 1
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
