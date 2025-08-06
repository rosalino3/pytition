from pytition.settings.base import *

ALLOWED_HOSTS = ['127.0.0.1', 'localhost', '[::1]', '0.0.0.0', '10.10.1.122']
SECRET_KEY = "*rrvgzrhpdr%7h!*hbb!s*!39@61y3wvx%t0%umv5u(1a_6a^o"
STATIC_URL = '/static/'
STATIC_ROOT = '/code/pytition/staticfiles'  
EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = 'smtp'        # ini harus sesuai nama service di docker-compose.yml
EMAIL_PORT = 2525
EMAIL_HOST_USER = ''
EMAIL_HOST_PASSWORD = ''
EMAIL_USE_TLS = False
EMAIL_USE_SSL = False
DEFAULT_FROM_EMAIL = 'noreply@yourdomain.com'
SITE_NAME = "Petição"

