from .models import Notification


def notifications_non_lues(request):
    if request.user.is_authenticated:
        nombre = Notification.objects.filter(
            utilisateur=request.user,
            lue=False
        ).count()
    else:
        nombre = 0

    return {
        "notifications_non_lues": nombre
    }