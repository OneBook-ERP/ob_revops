// Column sets shared by several tabs. Money columns are dropped for people who
// may not see money; the server has already removed the values.

export const leadLink = (row) => row.name && { name: 'Lead', params: { leadId: row.name } }
export const dealLink = (row) => row.name && { name: 'Deal', params: { dealId: row.name } }

export function funnelColumns(showMoney) {
	return [
		{ key: 'leads', label: 'Leads', format: 'num' },
		{ key: 'mqls', label: 'MQLs', format: 'num' },
		{ key: 'mql_rate', label: 'MQL rate', format: 'pct' },
		{ key: 'sqls', label: 'SQLs', format: 'num', hint: 'Converted to a deal' },
		{ key: 'won', label: 'Won', format: 'num' },
		...(showMoney
			? [
					{ key: 'spend', label: 'Spend', format: 'inr' },
					{ key: 'cpl', label: 'CPL', format: 'inr', hint: 'Spend ÷ leads' },
					{ key: 'cost_per_mql', label: 'Cost / MQL', format: 'inr', hint: 'Spend ÷ MQLs' },
				]
			: []),
	]
}

export const leadCard = [
	{ key: 'lead_name', label: 'Lead', link: leadLink },
	{ key: 'status', label: 'Status' },
	{ key: 'owner', label: 'Owner' },
]
