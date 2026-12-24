from django import forms


class UnpostPinField(forms.RegexField):
    def __init__(self, **kwargs):
        super().__init__(
            regex=r"\A[0-9]{4,8}\Z", label="Unpost PIN", strip=False,
            widget=forms.PasswordInput(attrs={"inputmode": "numeric", "autocomplete": "off"}),
            error_messages={"invalid": "Enter 4 to 8 digits."}, **kwargs,
        )
