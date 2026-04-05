import os
from pathlib import Path
from dotenv import load_dotenv

# Charger les variables du fichier .env (doit être à la racine avec manage.py)
load_dotenv()

# =========================================
# BASE
# =========================================
BASE_DIR = Path(__file__).resolve().parent.parent

#  SÉCURITÉ : Récupération des clés depuis le fichier .env
SECRET_KEY = os.getenv('SECRET_KEY', 'django-insecure-default-change-me')
DEBUG = os.getenv('DEBUG', 'True') == 'True'

#  OBLIGATOIRE (CORRECTION CSRF)
ALLOWED_HOSTS = ['127.0.0.1', 'localhost']

# =========================================
# APPLICATIONS
# =========================================
INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',

    'commercial.apps.CommercialConfig',
]

# =========================================
# MIDDLEWARE
# =========================================
MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware', # 🔴 CSRF (NE PAS SUPPRIMER)
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# =========================================
# URLS
# =========================================
ROOT_URLCONF = 'gestion.urls'

# =========================================
# TEMPLATES
# =========================================
TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [BASE_DIR / 'templates', BASE_DIR / 'commercial' / 'Templates'],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request', # 🔴 OBLIGATOIRE
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

# =========================================
# WSGI
# =========================================
WSGI_APPLICATION = 'gestion.wsgi.application'

# =========================================
# DATABASE (PostgreSQL - Sécurisé via .env)
# =========================================
DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': os.getenv('DB_NAME', 'GS_C'),
        'USER': os.getenv('DB_USER', 'postgres'),
        'PASSWORD': os.getenv('DB_PASSWORD', '0000'),
        'HOST': os.getenv('DB_HOST', 'localhost'),
        'PORT': os.getenv('DB_PORT', '5432'),
    }
}

# =========================================
# AUTHENTIFICATION
# =========================================
AUTH_USER_MODEL = 'commercial.CustomUser'

LOGIN_URL = '/accounts/login/'
LOGIN_REDIRECT_URL = 'commercial:dashboard'
LOGOUT_REDIRECT_URL = 'login'

# =========================================
# PASSWORD VALIDATION
# =========================================
AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# =========================================
# INTERNATIONALISATION
# =========================================
LANGUAGE_CODE = 'fr-fr'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True

# =========================================
# STATIC FILES
# =========================================
STATIC_URL = '/static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

# =========================================
# CSRF — 🔴 CORRECTION DÉFINITIVE
# =========================================
CSRF_TRUSTED_ORIGINS = [
    'http://127.0.0.1:8000',
    'http://localhost:8000'
]

CSRF_COOKIE_SECURE = False
SESSION_COOKIE_SECURE = False

# =========================================
# DEFAULT PK
# =========================================
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'