import { createContext, useContext, useState, useEffect, type ReactNode } from 'react'
import { fetchApi } from '@/lib/api'

interface Fund {
  fund_id: string
  fund_name: string
}

interface FundContextType {
  funds: Fund[]
  selectedFund: string
  setSelectedFund: (id: string) => void
  selectedFundName: string
}

const FundContext = createContext<FundContextType>({
  funds: [],
  selectedFund: '',
  setSelectedFund: () => {},
  selectedFundName: '',
})

export function FundProvider({ children }: { children: ReactNode }) {
  const [funds, setFunds] = useState<Fund[]>([])
  const [selectedFund, setSelectedFund] = useState('')

  useEffect(() => {
    fetchApi<Fund[]>('/api/portfolio/funds').then((data) => {
      setFunds(data)
      if (data.length > 0 && !selectedFund) {
        setSelectedFund(data[0].fund_id)
      }
    }).catch(() => {})
  }, [])

  const selectedFundName = funds.find((f) => f.fund_id === selectedFund)?.fund_name || ''

  return (
    <FundContext.Provider value={{ funds, selectedFund, setSelectedFund, selectedFundName }}>
      {children}
    </FundContext.Provider>
  )
}

export function useFund() {
  return useContext(FundContext)
}

export function isScotiaFund(fundId: string | null | undefined): boolean {
  return !!fundId && fundId.startsWith('SCOTIA_')
}
