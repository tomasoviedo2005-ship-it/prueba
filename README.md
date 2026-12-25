# Night Scent Import — Catálogo de perfumes

Catálogo web unificado de perfumes árabes, de diseñador/nicho y body splash (Ensenada, Buenos Aires).

## Cómo funciona la página unificada

Todo vive en un solo archivo: **`index.html`**.

- **Vista pública (clientes):** muestra el catálogo normal con consultas por WhatsApp, filtros y "Muestra disponible". **No muestra precios ni herramientas internas.**
- **Modo admin (vos):** tocá **"Acceso admin"** al pie de la página (o entrá directo a `.../Night-Scent-import/#admin`) e ingresá tu contraseña. Al entrar se activan:
  - Precios cifrados: compra, venta recomendable (`compra + $10.000` redondeado arriba al próximo mil) y dólares si el producto lo tiene cargado.
  - Botones **Pedido**, **Lista**, **Ordenar por precio**, **Copiar muestras**, **Copiar link** y **Subir historia a Instagram**.
  - Botón **Salir** para volver a la vista pública.
- **`privado.html`**: ahora es solo una redirección liviana a `./#admin` para que los enlaces viejos sigan funcionando (si querés, podés borrarlo).

## Actualización automática diaria (GitHub Actions)

El archivo `.github/workflows/actualizar-precios.yml` entra **todos los días a las 09:00 (hora Argentina)** a `gianitechimport.com`, lee el precio **mayorista x5** de cada perfume usando `equivalencias.json`, actualiza el bloque cifrado de `index.html` y publica los cambios automáticamente en GitHub Pages.

### Pasos para activarlo en GitHub (una sola vez)

1. **Subí todos los archivos** de esta carpeta a tu repositorio de GitHub (`nightscent-import/Night-Scent-import`), incluyendo la carpeta oculta `.github/workflows/actualizar-precios.yml`.
2. **Guardá tu contraseña en GitHub Secrets** (para que nadie la vea):
   - En tu repo: **Settings → Secrets and variables → Actions → New repository secret**.
   - **Name:** `NIGHT_SCENT_PASSWORD`
   - **Secret:** tu contraseña admin.
   - Tocá **Add secret**.
3. **Verificá permisos de escritura:**
   - **Settings → Actions → General → Workflow permissions** → elegí **Read and write permissions** → **Save**.
4. **Probalo ahora mismo:**
   - Entrá a la pestaña **Actions → Actualizar precios desde Gianitech → Run workflow**.
   - Al terminar, podés abrir la ejecución y ver el **resumen completo** de qué perfumes subieron o bajaron.

## Archivos incluidos

- `index.html`: catálogo público + modo admin con contraseña.
- `privado.html`: redirección liviana a `./#admin` (opcional).
- `equivalencias.json`: tabla que vincula tus 230 productos con el ID fijo de Gianitech (`escala: "5"`).
- `actualizar_precios.py`: script que actualiza y vuelve a cifrar los precios.
- `actualizar_precios.bat`: opcional para correrlo manualmente con doble clic en Windows.
- `.github/workflows/actualizar-precios.yml`: automatización diaria en GitHub.
- `.nojekyll`: evita que GitHub Pages procese el sitio con Jekyll.
