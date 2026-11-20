from django.shortcuts import render, redirect
from django.contrib.auth import login, logout
from django.utils.http import url_has_allowed_host_and_scheme
from .forms import LoginForm, RegisterForm

def login_view(request):
    redirect_to = request.POST.get('next', request.GET.get('next', ''))

    if request.user.is_authenticated:
        if redirect_to and url_has_allowed_host_and_scheme(url=redirect_to, allowed_hosts={request.get_host()}):
            return redirect(redirect_to)
        return redirect('home')

    if request.method == 'POST':
        form = LoginForm(request=request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            if redirect_to and url_has_allowed_host_and_scheme(url=redirect_to, allowed_hosts={request.get_host()}):
                return redirect(redirect_to)
            return redirect('home')
    else:
        form = LoginForm(request=request)

    return render(request, 'accounts/login.html', {
        'form': form,
        'next': redirect_to
    })


def register_view(request):
    redirect_to = request.POST.get('next', request.GET.get('next', ''))

    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        form = RegisterForm(data=request.POST)
        if form.is_valid():
            user = form.save()
            # Explicitly specify the backend used for login
            login(request, user, backend='apps.accounts.backends.EmailAuthBackend')
            if redirect_to and url_has_allowed_host_and_scheme(url=redirect_to, allowed_hosts={request.get_host()}):
                return redirect(redirect_to)
            return redirect('home')
    else:
        initial_role = request.GET.get('role', 'creator')
        if initial_role not in ['creator', 'client']:
            initial_role = 'creator'
        form = RegisterForm(initial={'role': initial_role})

    return render(request, 'accounts/register.html', {
        'form': form,
        'next': redirect_to
    })


def logout_view(request):
    logout(request)
    return redirect('home')
