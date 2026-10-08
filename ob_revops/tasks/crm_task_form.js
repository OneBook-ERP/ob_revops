// OB RevOps: closing a CRM task asks how it went and what happens next.
// Installed as a CRM Form Script by ob_revops/tasks/setup.py; edit it here, not in Desk.
class CRMTask {
  async status() {
    if (this.doc.status !== 'Done' || this.doc.outcome) return
    const data = await this.formDialog({
      title: __('How did it go?'),
      fields: [
        {
          fieldname: 'outcome',
          fieldtype: 'Select',
          label: __('Outcome'),
          options: 'Connected\nNo Answer\nCall Back\nNot Interested\nDone',
          reqd: 1,
        },
      ],
      defaults: { outcome: this.doc.task_type === 'Call' ? 'Connected' : 'Done' },
      submitLabel: __('Save outcome'),
    })
    if (data && data.outcome) this.doc.outcome = data.outcome
  }

  async onSave() {
    if (this.doc.status !== 'Done' || !this.doc.reference_docname) return
    const needed = await this.call('ob_revops.tasks.outcomes.needs_next_step', {
      reference_doctype: this.doc.reference_doctype,
      reference_docname: this.doc.reference_docname,
    })
    if (!needed) return
    const next = await this.formDialog({
      title: __("What's the next step?"),
      fields: [
        { fieldname: 'title', fieldtype: 'Data', label: __('Next step'), reqd: 1 },
        {
          fieldname: 'task_type',
          fieldtype: 'Select',
          label: __('Type'),
          options: 'Call\nEmail\nWhatsApp\nMeeting\nDemo\nProposal\nFollow-up\nOther',
        },
        { fieldname: 'due_date', fieldtype: 'Datetime', label: __('When'), reqd: 1 },
      ],
      defaults: { task_type: 'Follow-up' },
      submitLabel: __('Book next step'),
      cancelLabel: __('Not now'),
    })
    if (!next || !next.title) return
    await this.call('ob_revops.tasks.outcomes.create_next_step', {
      reference_doctype: this.doc.reference_doctype,
      reference_docname: this.doc.reference_docname,
      title: next.title,
      task_type: next.task_type,
      due_date: next.due_date,
      assigned_to: this.doc.assigned_to,
    })
    this.toast.success(__('Next step booked'))
  }
}
