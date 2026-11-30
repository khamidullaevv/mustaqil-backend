from django.apps import apps
from rest_framework import routers, serializers, viewsets


class _DynamicRouter(routers.DefaultRouter):
    """Router populated with every model declared in local Django apps."""


def _model_serializer(model):
    class DynamicSerializer(serializers.ModelSerializer):
        class Meta:
            model = model
            fields = "__all__"

    DynamicSerializer.__name__ = f"{model.__name__}Serializer"
    return DynamicSerializer


def _model_viewset(model):
    return type(
        f"{model.__name__}ViewSet",
        (viewsets.ModelViewSet,),
        {
            "queryset": model.objects.all(),
            "serializer_class": _model_serializer(model),
        },
    )


router = _DynamicRouter()

# Register models from app, accounts, exams, metrics and any other local app.
for app_config in apps.get_app_configs():
    if app_config.name.startswith("django."):
        continue

    for model in app_config.get_models():
        router.register(
            f"{app_config.label}/{model._meta.model_name}",
            _model_viewset(model),
            basename=f"{app_config.label}-{model._meta.model_name}",
        )

urlpatterns = router.urls


