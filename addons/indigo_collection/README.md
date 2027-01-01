# Indigo Door Collection

Módulo para Odoo 17 que depende de indigo_theme. La colección en /shop está disponible para visitantes y distribuidores. El código utiliza las familias SD y DD y los adjuntos del diseño. El logotipo y las escenas pertenecen al tema original. Las etiquetas de estilo y el orden destacado son una selección editorial local.

El formulario público «Request a quote» envía la solicitud a sales@indigodecors.com mediante el correo saliente de Odoo. La dirección del visitante se usa para responder. El formulario conserva los datos ante un fallo y muestra la confirmación cuando el servidor de correo acepta el mensaje. No crea pedidos. Los favoritos se guardan en el navegador.

## Imágenes y vídeos adaptativos

La portada pública usa estilos propios. El editor, las sesiones privadas y las páginas con consentimiento o analítica de Odoo conservan los paquetes de Odoo. La caché de cabecera se limita a visitantes anónimos. Después de modificar las vistas, actualizar el módulo y comprobar la portada antes y después de entrar como distribuidor.

Para renovar las variantes tras sustituir una foto o un vídeo, ejecutar `node scripts/indigo_storefront_media.cjs` desde la raíz con Sharp y FFmpeg con VP9 disponibles en el equipo de desarrollo. Las variantes se sirven desde `static/src/responsive` y `static/src/films`. Se conservan las fuentes y los MP4 completos. Al cambiar relaciones de aspecto o anchos nativos, revisar también los tamaños en `views/site.xml`.

Las miniaturas de los diseños almacenados en Odoo usan la ruta de la foto con el parámetro `preview`. Solo se procesan archivos mayores de 128 KiB. El detalle, la ampliación y los enlaces públicos para compartir conservan la URL original.

## Páginas públicas

La navegación compartida enlaza la portada, la colección, la galería, la historia, el programa de distribuidores y contacto. La galería admite filtros, ampliación, flechas y Escape. La lupa y la tecla `/` abren el buscador sobre la página actual. Las flechas recorren los resultados, Intro abre la coincidencia única y Escape vuelve al punto de partida. Los favoritos y el borrador de presupuesto se abren en la colección.

El buscador y la colección comparten el filtrado de `static/src/finder.js`. Se reutilizan los datos incluidos en la colección. Fuera de ella se consulta `/indigo/collection/search` sin precios y se filtra en el navegador. En Overview se anticipa la carga del índice. El buscador ofrece las variantes sencilla y doble por separado.

La plantilla `installed_projects` en `views/site.xml` selecciona las 12 fotos de la galería. «See it installed» utiliza las tres primeras, que encabezan también las categorías correspondientes. La galería muestra cada instalación una vez. Las dos puertas sencillas con vidrio lateral aparecen tanto en Single como en Sidelites.

- Ocho JPEG de `docs/instagram-kit/reales` se copiaron a `static/src/installed` sin modificar los archivos. Son las fotos 10, 07, 14, 09, 16, 15, 06 y 02. La 07 y la 06 ya tenían recortes de privacidad. La 06 procede de la subcarpeta `_limpias`.
- Cuatro fotografías de la colección anterior se sirven desde `indigo_theme/static/src/img/gallery` tras revisarlas visualmente. Son dd-07, dd-06, sl-03 y dd-10. La sl-03 muestra dos hojas y un montante superior, por eso está en Double.

La galería y las tres imágenes destacadas en portada usan los WebP de `static/src/installed/retouched`. Cada archivo conserva el nombre base de su JPEG y procede de un retoque individual con ImageGen. Las dimensiones en la plantilla corresponden a los WebP. Al ampliar, «Original» carga el JPEG sin retoque y «AI enhanced» vuelve al WebP. Los reflejos, la luz, el entorno y pequeños detalles de los herrajes pueden variar. Usar los originales como referencia de la instalación.

El responsable del proyecto confirmó el permiso para publicar los ocho JPEG indicados y sus retoques. Los 16 archivos se incluyen expresamente en Git. Las reglas de exclusión siguen protegiendo las fotos nuevas. Si falta parte del conjunto, la web muestra seis instalaciones del archivo del tema como alternativa.

Los formularios de contacto, alta de distribuidor y autenticación conservan el contenido nativo de Odoo y sus acciones. La solicitud de presupuesto usa la ruta POST `/indigo/quote`, con validación de campos, protección CSRF, destinatario fijo y una espera de 30 segundos por sesión tras un envío. Probar los envíos únicamente con un receptor SMTP local aislado.

## Distribuidores

En Overview, «Start tutorial» presenta cinco pasos con capturas de la demo local en `static/src/tutorial`. Los valores de ejemplo de las capturas son ilustrativos. «Try this search» abre el buscador real, que se puede cerrar para seguir el tutorial. Ningún paso del tutorial envía pedidos.

El acceso desde la cabecera lleva a /web/login?redirect=/my. La cuenta de portal debe tener la marca de distribuidor en su contacto o empresa. El catálogo añade el precio de la variante en el servidor solo para ese perfil. El editor interno mantiene el tema nativo.

- /my reúne accesos, favoritos y últimos pedidos del contacto. /my/orders permite buscar por referencia, cliente, diseño o número. Se mantienen los permisos del portal original para consultar y duplicar pedidos.
- /shop?search=86+doble+bronce abre la búsqueda filtrada. Intro abre el resultado único. La ficha usa el formulario del tema y muestra una revisión antes de enviar a /indigo/order/submit. Este envío confirma una venta y genera una orden de taller. En esta copia la venta usa el precio de catálogo de cero y el taller calcula sus propias tarifas. El detalle muestra line_charge del taller.
- /my/order/new conserva el alta directa de varias líneas para el contacto distribuidor. Genera una orden de taller sin pasar por la venta. El formulario original no recoge la marca ni el tipo de vidrio. Para especificarlos se debe usar la ficha de producto.

Para las pruebas usar solo la copia local aislada con correos y tareas programadas desactivados. Comprobar el cambio rápido de tipo y acabado en la ficha, la revisión, la confirmación y la concordancia de los datos con /my/order/<id>. Tras cerrar sesión, comprobar que la colección pública no incluya precios. Al actualizar el módulo y el tema, recargar los recursos estáticos.

## Entorno de esta demostración

La portada reutiliza copias de los clips de Indigo en `static/src/films`. Las tomas de entrada proceden de `docs/instagram-kit/generadas/higgsfield/clips-seedance/privacidad-recibidor.mp4` y `privacidad-fachada-noche.mp4`. Son visualizaciones y están separadas de las fotos de instalaciones. Los vídeos con audio proceden de `docs/instagram-kit/perfil/fijar/1-intro-who-we-are.mp4` y `2-transformacion.mp4`. Solo se descargan al abrir el reproductor. Se conservan las fuentes sin cambios.

Los destacados consultan el mismo catálogo público que la tienda. La selección da prioridad a ID36-SD, ID01-DD, ID85-SD e ID86-DD y completa los huecos con otras familias disponibles. No se crean productos para esta sección.

- Sitio en http://127.0.0.1:18074/shop
- Contenedor indigo-collection-local, base indigo_collection_local en indigo-route-local-db, trabajos programados desactivados.
- La base y el filestore se copiaron de una demo local. El módulo no importa datos al instalarse.
- Los archivos del módulo se montan desde addons en solo lectura. No necesita la maqueta HTML para funcionar.

Si Docker se reinicia, comprobar primero si el sitio responde. Con el contenedor de Odoo detenido, para volver a iniciar esta instancia en PowerShell:

```powershell
docker start indigo-route-local-db
docker start indigo-collection-local
docker exec -d indigo-collection-local odoo -c /tmp/local.conf --logfile=/tmp/server.log
```

Para detener únicamente la demo, usar `docker stop indigo-collection-local`. El servidor de PostgreSQL es compartido con otras demos locales.
