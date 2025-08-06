from django.forms import ModelForm, ValidationError
from django import forms
from django.utils.translation import gettext_lazy as _
from django.contrib.auth.forms import UserCreationForm, UsernameField
from django.contrib.auth import get_user_model
from django.utils.text import slugify
from django.utils.html import mark_safe, strip_tags

from .models import Signature, PetitionTemplate, Petition, Organization, PytitionUser, SlugModel
from .widgets import SwitchField
from .helpers import send_welcome_mail

import html
from tinymce.widgets import TinyMCE
from colorfield.fields import ColorWidget
from .models import Signature, DOCUMENT_TYPE_CHOICES


class SignatureForm(ModelForm):
    subscribed_to_mailinglist = forms.BooleanField(
                                    widget=forms.CheckboxInput(
                                        attrs={'class': 'form-check-input', 'group_class': 'form-check'}
                                    ),
                                    label_suffix="",
                                    required=False)
    document_type = forms.ChoiceField(
        choices=DOCUMENT_TYPE_CHOICES,
        label=_("Tipo de documento de identificação"),
        required=True,
        widget=forms.Select(attrs={'class': 'form-control eaFullWidthContent', 'group_class': 'form-group'})
    )
    
    numero_documento = forms.CharField(
    label=_("Número do documento"),
    required=True,
    widget=forms.TextInput(attrs={
        'class': 'form-control has-feedback eaFullWidthContent',
        'placeholder': _('Número do documento'),
        'group_class': 'form-group has-feedback'
    })
    )

    document_image = forms.FileField(
        label=_("Foto do documento"),
        required=False,
        help_text=_("Foto do BI, Cartão Eleitoral ou Passaporte"),
        widget=forms.ClearableFileInput(attrs={'class': 'form-control', 'accept': 'image/*'})
    )
    
    class Meta:
        model = Signature
        fields = [
            'first_name',
            'last_name',
            'phone',
            'email',
            'subscribed_to_mailinglist',
            'document_type',
            'numero_documento',
            'document_image',  # <-- ini penting agar file bisa disimpan
        ]
        widgets = {
            'first_name': forms.TextInput(attrs={
                'placeholder': _('First name *'),
                'class': 'form-control has-feedback eaFullWidthContent',
                'group_class': 'form-group has-feedback'
            }),
            'last_name': forms.TextInput(attrs={
                'placeholder': _('Last name *'),
                'class': 'form-control has-feedback eaFullWidthContent',
                'group_class': 'form-group has-feedback'
            }),
            'phone': forms.TextInput(attrs={
                'placeholder': _('Phone number'),
                'class': 'form-control has-feedback eaFullWidthContent',
                'group_class': 'form-group has-feedback'
            }),
            'email': forms.EmailInput(attrs={
                'placeholder': _('Email address *'),
                'class': 'form-control has-feedback eaFullWidthContent',
                'group_class': 'form-group has-feedback'
            }),
        }
        labels = {
            f: '' for f in ['first_name', 'last_name', 'phone', 'email']
        }

    def __init__(self, petition=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.petition = petition
        if not petition.has_newsletter:
            del self.fields['subscribed_to_mailinglist']
        else:
            self.fields['subscribed_to_mailinglist'].label = self.instance.petition.newsletter_text

class PetitionCreationStep1(forms.Form):
    ### Field yang sudah ada ###
    title = forms.CharField(
        max_length=200,
        label=_("Título da petição")
    )

    ### 🔹 Tambahan Baru ###
    descricao = forms.CharField(
        label=_("Descrição da petição"),
        widget=TinyMCE(attrs={'rows': 10}),
        required=True
    )

    supporting_document = forms.FileField(
        required=False,
        label=_("Anexar documento de apoio (PDF)"),
        help_text=_("Somente ficheiro em PDF"),
        widget=forms.ClearableFileInput(attrs={'accept': '.pdf'})
    )

    supporting_document_description = forms.CharField(
        required=False,
        label=_("Descrição do documento anexo"),
        widget=forms.Textarea(attrs={'rows': 2}),
        help_text=_("Descreva brevemente o conteúdo do documento PDF")
    )

    def clean_title(self):
        title = self.cleaned_data.get('title')
        filters = {'title': title}
        if self.owned_by_org:
            org = Organization.objects.get(slugname=self.orgslugname)
            filters.update({'org': org})
        else:
            user = PytitionUser.objects.get(user__username=self.username)
            filters.update({'user': user})
        results = Petition.objects.filter(**filters)
        if results.exists():
            self.add_error('title', ValidationError(
                _("Já existe uma petição com este título."),
                code="invalid"
            ))
        return title

    def __init__(self, *args, **kwargs):
        if "orgslugname" in kwargs:
            self.orgslugname = kwargs.pop("orgslugname")
            self.owned_by_org = True
        elif "user_name" in kwargs:
            self.owned_by_org = False
            self.username = kwargs.pop("user_name")
        else:
            raise ValueError(_("Deve fornecer o nome de uma organização ou de um utilizador."))
        super(PetitionCreationStep1, self).__init__(*args, **kwargs)


class PetitionCreationStep2(forms.Form):
    ### Ask for content ###
    # message = forms.CharField(widget=TinyMCE)
    supporting_image = forms.ImageField(
        required=False,
        label=_("Imagem de apoio"),
        help_text=_("Formato: JPG, PNG, etc.")
    )

    signature_document = forms.FileField(
        required=False,
        label=_("Documento de assinatura"),
        help_text=_("Ficheiro PDF, DOC, DOCX, XLS, XLSX"),
        widget=forms.ClearableFileInput(attrs={'accept': '.pdf,.doc,.docx,.xls,.xlsx'})
    )

    signature_document_description = forms.CharField(
        required=False,
        label=_("Descrição do documento de assinatura"),
        widget=forms.Textarea(attrs={'rows': 2}),
        help_text=_("Descreva brevemente o conteúdo ou propósito do documento.")
    )
    

class PetitionCreationStep3(forms.Form):
    # Field untuk admin
    publish = forms.BooleanField(required=False, label=_("Publish the petition now?"))

    # Field umum
    configure = forms.BooleanField(required=False, label=_("Save & Configure"))
    use_template = forms.BooleanField(widget=forms.HiddenInput, required=False, label=_("Use template"))
    template_id = forms.IntegerField(widget=forms.HiddenInput, required=False, label=_("Template id"))

    def __init__(self, *args, **kwargs):
        user = kwargs.pop('user', None)
        super(PetitionCreationStep3, self).__init__(*args, **kwargs)
        if user and not user.is_staff:
            # Hapus field publish untuk user biasa
            self.fields.pop('publish', None)


    
class ContentFormGeneric(forms.Form):
    ### Content of a Petition ###
    text = forms.CharField(widget=TinyMCE, required=False)
    target = forms.IntegerField(required=False)
    side_text = forms.CharField(widget=TinyMCE, required=False)
    footer_text = forms.CharField(widget=TinyMCE, required=False)
    footer_links = forms.CharField(widget=TinyMCE, required=False)
    sign_form_footer = forms.CharField(required=False)


class ContentFormPetition(forms.ModelForm):
    descricao = forms.CharField(
        label=_("Descrição da petição"),
        widget=TinyMCE(attrs={'rows': 10}),
        required=True
    )
    
    show_publication_date = forms.BooleanField(required=False, label=_("Show publication date"))
    
    class Meta:
        model = Petition
        fields = [
            'title',
            'publication_date',
            'show_publication_date',
            'paper_signatures',
            'descricao',
            'supporting_document',
            'supporting_document_description',
            'supporting_image',
            'signature_document',
            'signature_document_description',
            # Tambah field lain dari ContentFormGeneric jika mau pakai, contoh:
            'text',
            'target',
            'side_text',
            'footer_text',
            'footer_links',
            'sign_form_footer',
        ]
        widgets = {
            'publication_date': forms.DateInput(attrs={'type': 'date'}),
            'supporting_document_description': forms.Textarea(attrs={'rows': 2}),
            'signature_document_description': forms.Textarea(attrs={'rows': 2}),
            'text': TinyMCE(),
            'side_text': TinyMCE(),
            'footer_text': TinyMCE(),
            'footer_links': TinyMCE(),
        }


class ContentFormTemplate(ContentFormGeneric):
    name = forms.CharField(max_length=50)
    field_order = ('name', )


class EmailForm(forms.Form):
    ### E-mail settings of Petition ###
    confirmation_email_reply = forms.EmailField(max_length=100, required=False,
                                                label=_("Your contact email. It will be used as \"Reply-To\" field of"
                                                        " the confirmation email sent to signatories. People responding"
                                                        " to confirmation email will in fact respond to this address."))


# This form is not rendered like the others, it is just used to "parse" POSTed data
class SocialNetworkForm(forms.Form):
    ### Social Network settings of Petition ###
    twitter_description = forms.CharField(max_length=200, required=False)
    twitter_image = forms.FileField(max_length=500, required=False)
    org_twitter_handle = forms.CharField(max_length=20, required=False)
    remove_twitter_image = forms.BooleanField(required=False, initial=False)
    has_email_share_button = forms.BooleanField(required=False)
    has_facebook_share_button = forms.BooleanField(required=False)
    has_tumblr_share_button = forms.BooleanField(required=False)
    has_linkedin_share_button = forms.BooleanField(required=False)
    has_twitter_share_button = forms.BooleanField(required=False)
    has_mastodon_share_button = forms.BooleanField(required=False)
    has_whatsapp_share_button = forms.BooleanField(required=False)



class NewsletterForm(forms.Form):
    ### Newsletter settings of Petition ###
    has_newsletter = SwitchField(required=False, label=_("Does this petition have a newsletter?"))
    newsletter_text = forms.CharField(required=False)
    newsletter_subscribe_http_data = forms.CharField(max_length=1000, required=False)
    newsletter_subscribe_http_mailfield = forms.CharField(max_length=100,required=False)
    newsletter_subscribe_http_url = forms.CharField(max_length=1000, required=False)
    newsletter_subscribe_mail_subject = forms.CharField(max_length=1000, required=False)
    newsletter_subscribe_mail_from = forms.EmailField(required=False)
    newsletter_subscribe_mail_to = forms.EmailField(required=False)
    newsletter_subscribe_method = forms.ChoiceField(choices=Petition.NEWSLETTER_SUBSCRIBE_METHOD_CHOICES, required=False)
    newsletter_subscribe_mail_smtp_host = forms.CharField(max_length=100, required=False)
    newsletter_subscribe_mail_smtp_port = forms.IntegerField(required=False)
    newsletter_subscribe_mail_smtp_user = forms.CharField(max_length=200, required=False)
    newsletter_subscribe_mail_smtp_password = forms.CharField(max_length=200, required=False,
                                                              widget=forms.PasswordInput())
    newsletter_subscribe_mail_smtp_tls = SwitchField(required=False, label=_("Use TLS?"))
    newsletter_subscribe_mail_smtp_starttls = SwitchField(required=False, label=_("Use STARTTLS?"))

    newsletter_subscribe_mail_smtp_port.widget.attrs.update({'min': 1, 'max': 65535})

    def clean(self):
        # FIXME: WIP
        cleaned_data = super(NewsletterForm, self).clean()
        data = {}
        for field in self.base_fields:
            data[field] = cleaned_data.get(field)

        if data['newsletter_subscribe_mail_smtp_tls'] and data['newsletter_subscribe_mail_smtp_starttls']:
            self.add_error('newsletter_subscribe_mail_smtp_tls', ValidationError(_("You cannot select both TLS and STARTTLS."), code="invalid"))

        if data['newsletter_subscribe_mail_smtp_port'] < 1 or data['newsletter_subscribe_mail_smtp_port'] > 65535:
            self.add_error('newsletter_subscribe_mail_smtp_port', ValidationError(_("SMTP port must be >= 1 and <= 65535"),
                                                                                  code="invalid"))

        return self.cleaned_data


class StyleForm(forms.Form):
    ### Graphical UI style info of Petition ###
    bgcolor = forms.CharField(widget=ColorWidget, required=False)
    linear_gradient_direction = forms.ChoiceField(choices=Petition.LINEAR_GRADIENT_CHOICES, required=False)
    gradient_from = forms.CharField(widget=ColorWidget, required=False)
    gradient_to = forms.CharField(widget=ColorWidget, required=False)


class PytitionUserCreationForm(UserCreationForm):
    #answer = forms.IntegerField(required=True)
    email_confirm = forms.EmailField(widget=forms.HiddenInput, required=False)

    # insere nacionalidade
    nacionalidade = forms.ChoiceField(
        choices=[("Timorense", "Timorense"), ("Estrangeiro", "Estrangeiro")],
        required=True,
        label="Nacionalidade"
    )
    documentos_comprovativos = forms.ChoiceField(
        choices=[("BI", "BI"), ("Passaporte", "Passaporte")],
        required=True,
        label="Documento Comprovativo"
    )

    numero_documento = forms.CharField(
    max_length=50,
    required=True,
    label="Número do Documento"
    )

    data_validade = forms.DateField(
    required=True,
    label="Data de Validade",
    widget=forms.DateInput(attrs={'type': 'date'})
    )
    
    nu_contacto = forms.CharField(
        max_length=20,
        required=False,
        label="Número de Contacto"
    )

    morada = forms.CharField(
        required=False,
        label="Morada",
        widget=forms.Textarea(attrs={"rows": 2})
    )
    upload_documento = forms.ImageField(
    required=True,
    label="Carregar imagem do BI ou Passaporte"
    )

    class Meta:
        model = get_user_model()
        fields = ("username", "first_name", "last_name", "email", "email_confirm", "nu_contacto", "morada", "nacionalidade", "documentos_comprovativos", "numero_documento","upload_documento", "data_validade")
        field_classes = {'username': UsernameField}

    def __init__(self, request=None, *args, **kwargs):
        super(PytitionUserCreationForm, self).__init__(*args, **kwargs)
        self.fields['first_name'].required = True
        self.fields['email'].required = True
        self.request = request

    def clean(self):
        session = self.request.session
        cleaned_data = super(UserCreationForm, self).clean()
        numero_documento = cleaned_data.get("numero_documento")
        upload_documento = self.files.get("upload_documento")
         
         # Validasi upload dokumen wajib jika isi nomor dokumen
        if numero_documento and not upload_documento:
            self.add_error("upload_documento", "Por favor, carregue a imagem do documento de identificação.")

        if "answer" in cleaned_data and int(cleaned_data["answer"]) != session['answer']:
            self.add_error("answer", ValidationError(_("Wrong answer"), code="invalid"))
        if "email_confirm" in cleaned_data and cleaned_data["email_confirm"] != "":
            # Normal users should end up with email_confirm == "" because the field is hidden
            # Robots might fill up this field, thus we throw an error
            self.add_error("email_confirm", ValidationError("Incorrect email confirmation", code="invalid"))
        if 'answer' in cleaned_data:
            del cleaned_data['answer']
        if 'answer' in self.data:
            # QueryDict() objects are immutable!
            newdata = dict(self.data.items())
            del newdata['answer']
            self.data = newdata
        self.cleaned_data = cleaned_data
        return cleaned_data
    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            user.save()           
            if hasattr(user, 'pytitionuser'):
                user.pytitionuser.nacionalidade = self.cleaned_data['nacionalidade']
                user.pytitionuser.documentos_comprovativos = self.cleaned_data['documentos_comprovativos'] 
                user.pytitionuser.numero_documento = self.cleaned_data['numero_documento']
                user.pytitionuser.data_validade = self.cleaned_data['data_validade']
                user.pytitionuser.nu_contacto = self.cleaned_data['nu_contacto']
                user.pytitionuser.morada = self.cleaned_data['morada']
                user.pytitionuser.upload_documento = self.cleaned_data['upload_documento']

                user.pytitionuser.save()
        return user
    
    def send_success_email(self):
        send_welcome_mail(self.cleaned_data)

class UpdateInfoForm(forms.ModelForm):
    nacionalidade = forms.ChoiceField(
        choices=[("Timorense", "Timorense"), ("Estrangeiro", "Estrangeiro")],
        required=True,
        label="Nacionalidade"
    )
    documentos_comprovativos = forms.ChoiceField(
        choices=[("BI", "BI"), ("Passaporte", "Passaporte")],
        required=True,
        label="Documento Comprovativo"
    )
    numero_documento = forms.CharField(max_length=50, required=True, label="Número do Documento")
    data_validade = forms.DateField(required=True, label="Data de Validade", widget=forms.DateInput(attrs={'type': 'date'}))
    nu_contacto = forms.CharField(max_length=20, required=False, label="Número de Contacto")
    morada = forms.CharField(required=False, label="Morada", widget=forms.Textarea(attrs={"rows": 2}))
    upload_documento = forms.ImageField(required=False, label="Carregar novo documento (BI/Passaporte)")

    class Meta:
        model = get_user_model()
        fields = ("first_name", "last_name", "email",
                  "nacionalidade", "documentos_comprovativos", "numero_documento",
                  "data_validade", "nu_contacto", "morada", "upload_documento")

    def __init__(self, user, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = user
        self.fields['first_name'].initial = user.first_name
        self.fields['last_name'].initial = user.last_name
        self.fields['email'].initial = user.email
        if hasattr(user, 'pytitionuser'):
            pytuser = user.pytitionuser
            self.fields['nacionalidade'].initial = pytuser.nacionalidade
            self.fields['documentos_comprovativos'].initial = pytuser.documentos_comprovativos
            self.fields['numero_documento'].initial = pytuser.numero_documento
            self.fields['data_validade'].initial = pytuser.data_validade
            self.fields['nu_contacto'].initial = pytuser.nu_contacto
            self.fields['morada'].initial = pytuser.morada

    def save(self, commit=True):
        self.user.email = self.cleaned_data['email']
        self.user.first_name = self.cleaned_data['first_name']
        self.user.last_name = self.cleaned_data['last_name']
        if commit:
            self.user.save()
            if hasattr(self.user, 'pytitionuser'):
                pytuser = self.user.pytitionuser
                pytuser.nacionalidade = self.cleaned_data['nacionalidade']
                pytuser.documentos_comprovativos = self.cleaned_data['documentos_comprovativos']
                pytuser.numero_documento = self.cleaned_data['numero_documento']
                pytuser.data_validade = self.cleaned_data['data_validade']
                pytuser.nu_contacto = self.cleaned_data['nu_contacto']
                pytuser.morada = self.cleaned_data['morada']
                if self.cleaned_data.get('upload_documento'):
                    pytuser.upload_documento = self.cleaned_data['upload_documento']
                pytuser.save()
        return self.user


class DeleteAccountForm(forms.Form):
    validation = forms.CharField()

    def clean(self):
        cleaned_data = super(DeleteAccountForm, self).clean()
        valid = cleaned_data.get('validation')
        if valid != _("DROP MY ACCOUNT"):
            self.add_error('validation', ValidationError(_("You miss-typed the validation code"), code="invalid"))
        return self.cleaned_data


class OrgCreationForm(forms.ModelForm):
    class Meta:
        model = Organization
        fields = ('name', )

    def clean(self):
        cleaned_data = super(OrgCreationForm, self).clean()
        name = cleaned_data.get('name')
        if name in ['..', '.']:
            self.add_error('name',
                           ValidationError(_("This is an invalid Organization name. Please try something else."),
                                           code="invalid"))
        return self.cleaned_data
