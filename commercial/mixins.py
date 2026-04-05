# GESTION/commercial/mixins.py

from django.contrib.auth.mixins import AccessMixin
from django.shortcuts import redirect

class RoleRequiredMixin(AccessMixin): # Le nom de la classe doit être exact
    """
    Vérifie si l'utilisateur est connecté ET s'il possède l'un des rôles spécifiés.
    """
    required_roles = []
    
    def dispatch(self, request, *args, **kwargs):
        # 1. Vérifie si l'utilisateur est connecté
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        
        # 2. Vérifie si l'utilisateur est un superuser
        if request.user.is_superuser:
            return super().dispatch(request, *args, **kwargs)

        # 3. Vérifie le rôle de l'utilisateur
        user_role = request.user.role
        
        if user_role in self.required_roles:
            return super().dispatch(request, *args, **kwargs)
        
        # Si le rôle n'est pas autorisé, redirige vers le dashboard
        return redirect('commercial:dashboard')