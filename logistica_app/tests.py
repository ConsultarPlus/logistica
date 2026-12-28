from datetime import date, timedelta
from urllib.parse import parse_qs, urlparse

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.text import capfirst

from .models import Camion, Chofer, Cliente, HojaRuta, Remito


class LogisticaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('test', password='test1234')
        self.client.login(username='test', password='test1234')
        self.cli1 = Cliente.objects.create(codigo='C1', descripcion='Cliente Uno')
        self.cli2 = Cliente.objects.create(codigo='C2', descripcion='Cliente Dos')
        self.chofer = Chofer.objects.create(nombre='Juan', apellido='Pérez', dni='30123456')
        self.camion = Camion.objects.create(codigo_interno=1, marca='Iveco', modelo='Tector', patente='ab 123 cd')
        self.r1 = Remito.objects.create(cliente=self.cli1, numero_cliente='0001-1',
                                        cantidad_bultos=5, origen='Depósito', destino_localidad='Rosario',
                                        destino_domicilio='Córdoba 100')
        self.r2 = Remito.objects.create(cliente=self.cli2, numero_cliente='A-77',
                                        cantidad_bultos=3, origen='Depósito', destino_localidad='Santa Fe',
                                        destino_domicilio='San Martín 200')

    def datos_hoja(self, renglones):
        data = {
            'chofer': self.chofer.pk, 'camion': self.camion.pk, 'fecha': '2026-12-04', 'estado': '1',
            'detalles-TOTAL_FORMS': str(len(renglones)), 'detalles-INITIAL_FORMS': '0',
            'detalles-MIN_NUM_FORMS': '0', 'detalles-MAX_NUM_FORMS': '1000',
        }
        for i, (cli, rem) in enumerate(renglones):
            data[f'detalles-{i}-cliente'] = cli.pk
            data[f'detalles-{i}-remito'] = rem.pk
        return data

    def test_patente_normalizada(self):
        self.assertEqual(self.camion.patente, 'AB123CD')

    def test_paginas_cargan(self):
        for nombre in ['inicio', 'status', 'estadisticas', 'cliente_lista', 'chofer_lista', 'camion_lista', 'remito_lista',
                       'hoja_ruta_lista', 'cliente_alta', 'chofer_alta', 'camion_alta', 'remito_alta',
                       'hoja_ruta_alta']:
            self.assertEqual(self.client.get(reverse(nombre)).status_code, 200, nombre)

    def test_totales_enlazan_a_cada_entidad(self):
        inicio = self.client.get(reverse('inicio'))
        for _, _, enlace in inicio.context['totales']:
            self.assertContains(inicio, f'<a href="{enlace}" class="card')
            self.assertEqual(self.client.get(enlace).status_code, 200)

    def test_rutas_del_dia(self):
        hoy = timezone.localdate()
        de_hoy, _ = [HojaRuta.objects.create(chofer=self.chofer, camion=self.camion, fecha=f)
                     for f in (hoy, hoy - timedelta(days=1))]
        resp = self.client.get(reverse('inicio'))
        self.assertEqual(list(resp.context['hojas_del_dia']), [de_hoy])
        self.assertEqual(len(resp.context['ultimas_hojas']), 2)

    def test_status_semanal(self):
        # Se carga después pero tiene código menor: va primero
        Camion.objects.filter(pk=self.camion.pk).update(codigo_interno=10)
        otro = Camion.objects.create(codigo_interno=2, marca='Scania', modelo='P310', patente='AC456EF')
        # El 04/12/2026 es viernes; la semana va del 30/11 al 06/12
        viernes, _ = [HojaRuta.objects.create(chofer=self.chofer, camion=self.camion, fecha=f)
                      for f in ('2026-12-04', '2026-12-07')]
        url = reverse('status')
        resp = self.client.get(url, {'semana': '2026-12-02'})
        self.assertEqual([c for c, _ in resp.context['filas']], [otro, self.camion])
        self.assertEqual(resp.context['filas'][1][1], [[], [], [], [], [viernes], [], []])
        for texto in ('30/11/2026', '06/12/2026', '?semana=2026-11-23', '?semana=2026-12-07'):
            self.assertContains(resp, texto)
        self.assertEqual(self.client.get(url, {'semana': '2026-13-45'}).status_code, 200)

    def test_estadisticas(self):
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1), (self.cli2, self.r2)]))
        hoy = timezone.localdate()
        HojaRuta.objects.update(fecha=hoy, km_recorridos=120)
        HojaRuta.objects.create(chofer=self.chofer, camion=self.camion, fecha=hoy, km_recorridos=30)
        HojaRuta.objects.create(chofer=self.chofer, camion=self.camion, fecha=hoy)  # sin km: no suma
        resp = self.client.get(reverse('estadisticas'))
        resumenes = {titulo: (columnas, filas) for titulo, columnas, filas in resp.context['resumenes']}
        self.assertEqual(resumenes['Por mes (últimos 12)'][1], [(capfirst(date_format(hoy, 'F Y')), [1, 2, 8])])
        self.assertEqual(resumenes['Clientes con más bultos'][1], [(self.cli1, [1, 1, 5]), (self.cli2, [1, 1, 3])])
        self.assertEqual(resumenes['Km recorridos por camión'][1], [(self.camion, [2, 150])])
        self.assertEqual(resumenes['Km recorridos por chofer'][1], [(self.chofer, [2, 150])])
        columnas, filas = resumenes['Hojas de ruta mensuales por camión']
        self.assertEqual(len(columnas), 6)
        self.assertEqual(filas, [(self.camion, [0, 0, 0, 0, 0, 3])])
        self.assertEqual(resumenes['Hojas de ruta por estado'][1], [('Ruta no iniciada', [3])])

    def test_ordenar_hojas_de_ruta(self):
        otro = Chofer.objects.create(nombre='Ana', apellido='Acosta', dni='31123456')
        primera = HojaRuta.objects.create(chofer=self.chofer, camion=self.camion, fecha='2026-12-01')
        segunda = HojaRuta.objects.create(chofer=otro, camion=self.camion, fecha='2026-12-02')
        url = reverse('hoja_ruta_lista')
        self.assertEqual(list(self.client.get(url, {'orden': 'chofer'}).context['object_list']), [segunda, primera])
        resp = self.client.get(url, {'orden': '-codigo', 'q': ''})
        self.assertEqual(list(resp.context['object_list']), [segunda, primera])
        # Un nuevo clic invierte el orden y conserva los filtros
        self.assertContains(resp, 'href="?orden=codigo&amp;q="')
        self.assertContains(resp, 'bi-caret-down-fill')

    def test_hoja_ruta_imprimible_desde_listado(self):
        hoja = HojaRuta.objects.create(chofer=self.chofer, camion=self.camion, fecha='2026-12-01')
        self.assertContains(self.client.get(reverse('hoja_ruta_lista')), 'js-imprimir')
        resp = self.client.get(reverse('hoja_ruta_detalle', args=[hoja.pk]))
        self.assertEqual(resp.headers['X-Frame-Options'], 'SAMEORIGIN')

    def test_remitos_sin_asignar(self):
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1)]))
        resp = self.client.get(reverse('remito_lista'), {'sin_asignar': '1'})
        self.assertEqual(list(resp.context['object_list']), [self.r2])

    def test_paginacion_conserva_filtros(self):
        for i in range(21):
            Remito.objects.create(cliente=self.cli1, numero_cliente=f'P{i}', cantidad_bultos=1, origen='Depósito',
                                  destino_localidad='Rosario', destino_domicilio='Mitre 1')
        resp = self.client.get(reverse('remito_lista'), {'sin_asignar': '1'})
        self.assertContains(resp, 'href="?sin_asignar=1&amp;page=2"')

    def test_requiere_login(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('cliente_lista')).status_code, 302)

    def test_health_sin_login(self):
        self.client.logout()
        self.assertEqual(self.client.get('/health/').status_code, 200)

    def test_codigos_automaticos(self):
        self.assertEqual(self.r2.codigo_interno, self.r1.codigo_interno + 1)

        # Se ve en el formulario, pero lo que se envíe se ignora
        codigo = self.chofer.codigo
        url = reverse('chofer_modificacion', args=[self.chofer.pk])
        self.assertContains(self.client.get(url), f'value="{codigo}"')
        resp = self.client.post(url, {'codigo': '99999', 'nombre': 'Pedro', 'apellido': 'Pérez', 'dni': '30123456'})
        self.assertRedirects(resp, reverse('chofer_lista'))
        self.chofer.refresh_from_db()
        self.assertEqual((self.chofer.codigo, self.chofer.nombre), (codigo, 'Pedro'))

    def test_codigo_de_camion_manual(self):
        datos = {'codigo_interno': '25', 'marca': 'Scania', 'modelo': 'P310', 'patente': 'AC456EF'}
        self.assertRedirects(self.client.post(reverse('camion_alta'), datos), reverse('camion_lista'))
        otro = Camion.objects.get(codigo_interno=25)
        url = reverse('camion_modificacion', args=[otro.pk])
        self.assertRedirects(self.client.post(url, {**datos, 'codigo_interno': '40'}), reverse('camion_lista'))
        otro.refresh_from_db()
        self.assertEqual(otro.codigo_interno, 40)

        # No se puede repetir el de otro camión
        resp = self.client.post(url, {**datos, 'codigo_interno': str(self.camion.codigo_interno)})
        self.assertEqual(resp.status_code, 200)

    def test_admin_muestra_codigos(self):
        self.client.force_login(User.objects.create_superuser('admin', password='test1234'))
        for nombre, obj in [('chofer', self.chofer), ('camion', self.camion), ('remito', self.r1)]:
            self.assertEqual(self.client.get(reverse(f'admin:logistica_app_{nombre}_add')).status_code, 200)
            resp = self.client.get(reverse(f'admin:logistica_app_{nombre}_change', args=[obj.pk]))
            self.assertEqual(resp.status_code, 200)

    def test_alta_chofer_y_busqueda(self):
        resp = self.client.post(reverse('chofer_alta'), {
            'nombre': 'Ana', 'apellido': 'Gómez', 'fecha_nacimiento': '1990-05-01',
            'dni': '35111222', 'domicilio': 'Calle 1', 'cuit': '27-35111222-4', 'observaciones': ''})
        self.assertRedirects(resp, reverse('chofer_lista'))
        resp = self.client.get(reverse('chofer_lista'), {'q': 'gómez'})
        self.assertContains(resp, '35111222')

    def test_crear_hoja_ruta_con_dos_clientes(self):
        resp = self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1), (self.cli2, self.r2)]))
        hoja = HojaRuta.objects.get()
        self.assertRedirects(resp, reverse('hoja_ruta_detalle', args=[hoja.pk]))
        self.assertEqual(hoja.detalles.count(), 2)
        self.assertEqual(hoja.total_bultos, 8)
        detalle = self.client.get(reverse('hoja_ruta_detalle', args=[hoja.pk]))
        self.assertContains(detalle, 'A-77')

    def test_remito_de_otro_cliente_rechazado(self):
        resp = self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r2)]))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'no pertenece a ese cliente')
        self.assertFalse(HojaRuta.objects.exists())

    def test_hoja_sin_remitos_permitida(self):
        resp = self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([]), follow=True)
        self.assertContains(resp, 'no tiene remitos')
        self.assertEqual(HojaRuta.objects.get().total_bultos, 0)

    def test_remito_no_se_asigna_dos_veces(self):
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1)]))
        resp = self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1)]))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(HojaRuta.objects.count(), 1)

    def test_editar_hoja_ruta(self):
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1)]))
        hoja = HojaRuta.objects.get()
        det = hoja.detalles.get()
        self.assertEqual(self.client.get(reverse('hoja_ruta_modificacion', args=[hoja.pk])).status_code, 200)
        data = self.datos_hoja([(self.cli1, self.r1), (self.cli2, self.r2)])
        data['detalles-INITIAL_FORMS'] = '1'
        data['detalles-0-id'] = det.pk
        data['detalles-0-hoja_ruta'] = hoja.pk
        resp = self.client.post(reverse('hoja_ruta_modificacion', args=[hoja.pk]), data)
        self.assertEqual(resp.status_code, 302, resp.content[:2000])
        self.assertEqual(hoja.detalles.count(), 2)

    def test_remito_en_hoja_de_ruta_bloqueado(self):
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1)]))
        url = reverse('remito_modificacion', args=[self.r1.pk])
        datos = {'cliente': self.cli2.pk, 'numero_cliente': '0001-1', 'cantidad_bultos': 9,
                 'origen': 'Depósito', 'destino_localidad': 'Rosario', 'destino_domicilio': 'Córdoba 100'}

        self.assertContains(self.client.get(url, follow=True), 'no se puede modificar')
        self.assertContains(self.client.post(url, datos), 'no se puede modificar')
        self.r1.refresh_from_db()
        self.assertEqual((self.r1.cliente, self.r1.cantidad_bultos), (self.cli1, 5))
        self.assertNotContains(self.client.get(reverse('remito_lista')), url)

        # Al quitarlo de la hoja se puede volver a modificar
        HojaRuta.objects.get().detalles.all().delete()
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertRedirects(self.client.post(url, datos), reverse('remito_lista'))
        self.r1.refresh_from_db()
        self.assertEqual((self.r1.cliente, self.r1.cantidad_bultos), (self.cli2, 9))

    def test_estado_hoja_ruta(self):
        self.assertContains(self.client.get(reverse('hoja_ruta_alta')), '<option value="1" selected>Ruta no iniciada</option>')
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([]))
        hoja = HojaRuta.objects.get()
        self.client.post(reverse('hoja_ruta_modificacion', args=[hoja.pk]), {**self.datos_hoja([]), 'estado': '3'})
        self.assertContains(self.client.get(reverse('hoja_ruta_lista')), 'En tránsito')

    def test_enlace_google_maps(self):
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1), (self.cli2, self.r2)]))
        hoja = HojaRuta.objects.get()
        self.assertContains(self.client.get(reverse('hoja_ruta_lista')), 'Ver hoja de ruta en google maps', count=1)
        [enlace] = hoja.enlaces_google_maps
        datos = parse_qs(urlparse(enlace).query)
        self.assertEqual(datos['origin'], ['Depósito, Argentina'])
        # El orden es el de la hoja (por descripción del cliente)
        self.assertEqual(datos['waypoints'], ['San Martín 200, Santa Fe, Argentina'])
        self.assertEqual(datos['destination'], ['Córdoba 100, Rosario, Argentina'])

        # Con muchas paradas se divide en tramos encadenados
        for i in range(12):
            remito = Remito.objects.create(cliente=self.cli1, numero_cliente=f'X{i}', cantidad_bultos=1, origen='Depósito',
                                           destino_localidad='Rosario', destino_domicilio=f'Mitre {i}')
            hoja.detalles.create(cliente=self.cli1, remito=remito)
        tramos = [parse_qs(urlparse(e).query) for e in hoja.enlaces_google_maps]
        self.assertEqual(len(tramos), 2)
        self.assertEqual(tramos[0]['destination'], tramos[1]['origin'])
        self.assertEqual(len(tramos[0]['waypoints'][0].split('|')), 9)

        hoja.detalles.all().delete()
        self.assertEqual(hoja.enlaces_google_maps, [])

    def test_no_borra_cliente_con_remitos(self):
        resp = self.client.post(reverse('cliente_baja', args=[self.cli1.pk]), follow=True)
        self.assertContains(resp, 'No se puede eliminar')
        self.assertTrue(Cliente.objects.filter(pk=self.cli1.pk).exists())

    def test_modificar_chofer_camion_y_quitar_remito(self):
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1), (self.cli2, self.r2)]))
        hoja = HojaRuta.objects.get()
        d1, d2 = hoja.detalles.order_by('remito__codigo_interno')
        otro_chofer = Chofer.objects.create(nombre='Ana', apellido='Gómez', dni='35111222')
        otro_camion = Camion.objects.create(codigo_interno=2, marca='Scania', modelo='P310', patente='AC456EF')

        pagina = self.client.get(reverse('hoja_ruta_modificacion', args=[hoja.pk]))
        self.assertContains(pagina, 'Quitar')

        data = self.datos_hoja([(self.cli1, self.r1), (self.cli2, self.r2)])
        data.update({
            'chofer': otro_chofer.pk, 'camion': otro_camion.pk,
            'detalles-INITIAL_FORMS': '2',
            'detalles-0-id': d1.pk, 'detalles-1-id': d2.pk,
            'detalles-1-DELETE': 'on',  # quitar el remito R2
        })
        resp = self.client.post(reverse('hoja_ruta_modificacion', args=[hoja.pk]), data)
        self.assertEqual(resp.status_code, 302)
        hoja.refresh_from_db()
        self.assertEqual(hoja.chofer, otro_chofer)
        self.assertEqual(hoja.camion, otro_camion)
        self.assertEqual(list(hoja.detalles.values_list('remito__codigo_interno', flat=True)), [self.r1.codigo_interno])

        # R2 quedó libre: se puede usar en otra hoja
        resp = self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli2, self.r2)]))
        self.assertEqual(resp.status_code, 302)

    def test_se_pueden_quitar_todos_los_remitos(self):
        self.client.post(reverse('hoja_ruta_alta'), self.datos_hoja([(self.cli1, self.r1)]))
        hoja = HojaRuta.objects.get()
        data = self.datos_hoja([(self.cli1, self.r1)])
        data.update({'detalles-INITIAL_FORMS': '1', 'detalles-0-id': hoja.detalles.get().pk,
                     'detalles-0-DELETE': 'on'})
        resp = self.client.post(reverse('hoja_ruta_modificacion', args=[hoja.pk]), data)
        self.assertRedirects(resp, reverse('hoja_ruta_detalle', args=[hoja.pk]))
        self.assertEqual(hoja.detalles.count(), 0)
