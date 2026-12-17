from config import settings


def cuda_available():
    # torch se importa aqui para no cargarlo si no hace falta
    import torch

    return torch.cuda.is_available()


# auto usa la gpu si hay cuda y si no el procesador, cualquier otro valor se respeta tal cual
def resolve_device(setting=settings.DEVICE, has_cuda=cuda_available):
    if setting == "auto":
        return 0 if has_cuda() else "cpu"
    return setting
