from django import template

register = template.Library()


@register.filter
def atributo(obj, nombre):
    """Devuelve obj.<nombre>; permite armar tablas genéricas en las plantillas."""
    valor = getattr(obj, nombre, '')
    return '' if valor is None else valor
