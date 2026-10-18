// frappe-ui pieces whose home moved between CRM releases. frappe-ui 1.0.0-rc.2
// (CRM 1.88) moved the legacy ListView family and the v1 charts to
// `frappe-ui/experimental`; 1.0.0-beta.29 (CRM 1.87) has them at the root. A named
// import of either path fails the build on the other, so read both namespaces.
import * as root from 'frappe-ui'
import * as experimental from 'frappe-ui/experimental'

function pick(name) {
	const component = root[name] || experimental[name]
	if (!component) throw new Error(`frappe-ui has no ${name} in this CRM release`)
	return component
}

export const ListView = pick('ListView')
export const ListHeader = pick('ListHeader')
export const ListRows = pick('ListRows')
export const ListRow = pick('ListRow')
export const ListRowItem = pick('ListRowItem')
export const AxisChart = pick('AxisChart')
export const FunnelChart = pick('FunnelChart')
