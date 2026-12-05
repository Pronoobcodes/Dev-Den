from chat.models import PrivateMessage


def global_context(request):
    if request.user.is_authenticated:
        unread_count = PrivateMessage.objects.filter(
            recipient=request.user,
            read=False
        ).count()
    else:
        unread_count = 0
    return {'unread_count': unread_count}
