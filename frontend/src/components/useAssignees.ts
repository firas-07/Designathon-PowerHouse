import { useQuery } from '@tanstack/react-query'

import { api } from '../api/client'
import type { Assignee } from '../api/types'

export const useAssignees = () => useQuery({ queryKey: ['assignees'], queryFn: () => api.get<Assignee[]>('/api/assignees') })
