from . import indigo_stage
from . import indigo_design
from . import indigo_ai_image
from . import indigo_catalog_draft
from . import indigo_dealer
# Antes que indigo_order: de aqui saca sus helpers geograficos.
from . import indigo_zip_geo
from . import indigo_install_range
from . import indigo_hold_reason
from . import indigo_order
from . import indigo_route
from . import indigo_order_line
from . import indigo_order_incident
from . import indigo_contractor_rate
from . import indigo_payout  # payout + payout.line
from . import indigo_stock
from . import indigo_notification
from . import indigo_sale_bridge
from . import indigo_dashboard
from . import indigo_brand
from . import indigo_install_zone
from . import indigo_design_price
from . import indigo_team
from . import indigo_config
from . import res_users_mcp_key
# Despues de indigo_order e indigo_install_range: los extiende.
from . import indigo_invoicing
# Dos etapas de pintura (Michel e Indigo): extiende indigo_order y la regla de pago.
from . import indigo_paint_shops
from . import indigo_costing
# Registro de actividad: va el ultimo, se mezcla en modelos de todo el modulo.
from . import indigo_audit
