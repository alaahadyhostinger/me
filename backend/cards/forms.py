from django import forms
from django.forms import inlineformset_factory

from cards.models import Card, Question, SocialLink


class CardForm(forms.ModelForm):
    class Meta:
        model = Card
        fields = ["slug", "published", "full_name", "title", "company", "bio", "phone", "email", "website",
                  "brand_color", "backdrop_color", "key_threshold", "feet_at", "save_contact_cue"]
        widgets = {
            "bio": forms.Textarea(attrs={"rows": 3}),
            "brand_color": forms.TextInput(attrs={"type": "color"}),
            "backdrop_color": forms.TextInput(attrs={"type": "color"}),
            "key_threshold": forms.NumberInput(attrs={"min": 10, "max": 200}),
            "feet_at": forms.NumberInput(attrs={"min": 0.5, "max": 1, "step": 0.005}),
            "save_contact_cue": forms.NumberInput(attrs={"min": 0, "max": 60, "step": 0.1}),
        }

    def __init__(self, *args, ent=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["slug"].help_text = "Your card lives at me.alaahady.com/<this>."
        if ent is not None and not ent.custom_color:
            self.fields["brand_color"].disabled = True
            self.fields["brand_color"].help_text = "Custom colours come with Pro."

    def clean_slug(self):
        return self.cleaned_data["slug"].strip().lower()


class NewCardForm(forms.ModelForm):
    class Meta:
        model = Card
        fields = ["slug", "full_name"]

    def clean_slug(self):
        return self.cleaned_data["slug"].strip().lower()


SocialFormSet = inlineformset_factory(Card, SocialLink, fields=["kind", "url", "label", "position"],
                                      extra=2, max_num=8, can_delete=True)
QuestionFormSet = inlineformset_factory(Card, Question, fields=["position", "label"], extra=4, max_num=4,
                                        can_delete=True)


class UploadForm(forms.Form):
    file = forms.FileField()
