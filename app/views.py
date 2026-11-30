from django.apps import apps
from rest_framework import routers, serializers, viewsets


class _DynamicRouter(routers.DefaultRouter):
    """Router that is populated with every model in this Django app."""


def _model_serializer(model):
    class DynamicSerializer(serializers.ModelSerializer):
        class Meta:
            model = model
            fields = "__all__"

    DynamicSerializer.__name__ = f"{model.__name__}Serializer"
    return DynamicSerializer


router = _DynamicRouter()

for model in apps.get_app_config("app").get_models():
    serializer = _model_serializer(model)

    class DynamicViewSet(viewsets.ModelViewSet):
        queryset = model.objects.all()
        serializer_class = serializer

    DynamicViewSet.__name__ = f"{model.__name__}ViewSet"
    router.register(
        model._meta.model_name,
        DynamicViewSet,
        basename=model._meta.model_name,
    )

urlpatterns = router.urls


