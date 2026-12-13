export function normalizeSearchText(value) {
  return String(value ?? '')
    .toLowerCase()
    .normalize('NFD')
    .replace(/\p{M}/gu, '')
    .replaceAll('đ', 'd')
}

export function isRecordedAttended(person) {
  if (!person) return false
  if (person.official) {
    return person.official === 'present' || person.official === 'late'
  }
  return person.proposal === 'present' || person.proposal === 'late'
}

export function partitionRoster(participants = []) {
  const unique = new Map()
  for (const member of participants) {
    if (member && !unique.has(member.student_id)) {
      unique.set(member.student_id, member)
    }
  }
  const all = [...unique.values()]
  const attended = []
  const pending = []
  for (const member of all) {
    if (isRecordedAttended(member)) attended.push(member)
    else pending.push(member)
  }
  attended.sort((a, b) => {
    const timeA = a.stable_at ? new Date(a.stable_at).getTime() : 0
    const timeB = b.stable_at ? new Date(b.stable_at).getTime() : 0
    if (timeB !== timeA) return timeB - timeA
    return String(a.student_code).localeCompare(String(b.student_code))
  })
  pending.sort((a, b) => String(a.student_code).localeCompare(String(b.student_code)))
  const total = all.length
  const attendedCount = attended.length
  const pendingCount = pending.length
  const percent = total > 0 ? Math.round((attendedCount / total) * 100) : 0
  return { total, attended, pending, attendedCount, pendingCount, percent }
}

export function filterRosterEntries(partition, filter = 'all', query = '') {
  const normalized = normalizeSearchText(query.trim())
  const match = (person) =>
    !normalized || normalizeSearchText(`${person.full_name} ${person.student_code}`).includes(normalized)

  const attended = filter === 'pending' ? [] : partition.attended.filter(match)
  const pending = filter === 'attended' ? [] : partition.pending.filter(match)
  return {
    attended,
    pending,
    visibleCount: attended.length + pending.length,
    hasQuery: Boolean(normalized),
  }
}

export function formatElapsedSeconds(totalSeconds) {
  const safe = Math.max(0, Math.floor(Number.isFinite(totalSeconds) ? totalSeconds : 0))
  const hours = Math.floor(safe / 3600)
  const minutes = Math.floor((safe % 3600) / 60)
  const seconds = safe % 60
  return [hours, minutes, seconds].map((part) => String(part).padStart(2, '0')).join(':')
}

export function classifyFaceOverlay(face, participantById) {
  if (!face || face.status !== 'matched') {
    return {
      kind: 'unknown',
      tone: 'warning',
      statusText: 'Chưa xác định',
      title: 'Chưa xác định',
      checked: false,
    }
  }
  const participant = participantById?.get(face.student_id)
  const title = face.full_name ? `${face.full_name} · ${face.student_code}` : face.student_code || 'Sinh viên'
  if (participant?.official === 'present' || participant?.official === 'late') {
    return {
      kind: 'confirmed',
      tone: 'success',
      statusText: 'Đã điểm danh',
      title,
      checked: true,
    }
  }
  if (participant?.proposal === 'present' || participant?.proposal === 'late') {
    return {
      kind: 'recorded',
      tone: 'success',
      statusText: 'Đã ghi nhận · Chờ XN',
      title,
      checked: true,
    }
  }
  return {
    kind: 'pending',
    tone: 'info',
    statusText: 'Đã nhận diện · Chờ ổn định',
    title,
    checked: false,
  }
}

export function deoverlapLabelBoxes(boxes, viewHeight, gap = 4) {
  const placed = []
  for (const box of boxes) {
    let top = Math.max(4, Math.min(box.top, Math.max(4, viewHeight - box.height - 4)))
    for (let attempt = 0; attempt < 6; attempt++) {
      const collides = placed.some(
        (other) =>
          box.left < other.left + other.width + gap &&
          box.left + box.width + gap > other.left &&
          top < other.top + other.height + gap &&
          top + box.height + gap > other.top,
      )
      if (!collides) break
      const nextTop = top - box.height - gap
      top = nextTop >= 4 ? nextTop : Math.min(viewHeight - box.height - 4, top + box.height + gap)
    }
    placed.push({ ...box, top })
  }
  return placed
}
