from django.shortcuts import render


def _render_fallback(request, status_code, eyebrow, title, message):
    """Render the shared user-friendly fallback page for unhandled errors."""
    return render(
        request,
        'fallback.html',
        {
            'status_code': status_code,
            'eyebrow': eyebrow,
            'title': title,
            'message': message,
        },
        status=status_code,
    )


def custom_400(request, exception=None):
    return _render_fallback(
        request,
        status_code=400,
        eyebrow='Invalid Request',
        title="We couldn't process that request",
        message='Something in the request looked invalid. Please go back and try again.',
    )


def custom_403(request, exception=None):
    return _render_fallback(
        request,
        status_code=403,
        eyebrow='Access Restricted',
        title="You don't have access to this page",
        message='If you believe this is a mistake, try signing in with a different account.',
    )


def custom_404(request, exception=None):
    return _render_fallback(
        request,
        status_code=404,
        eyebrow='Not Yet Available',
        title="This feature isn't ready yet",
        message="The page or action you requested isn't implemented yet or doesn't exist.",
    )


def custom_500(request):
    return _render_fallback(
        request,
        status_code=500,
        eyebrow='Something Went Wrong',
        title="We hit an unexpected snag",
        message="This action isn't available right now. Please head back and try again.",
    )
