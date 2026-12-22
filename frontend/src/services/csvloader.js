
import Papa from 'papaparse'

export async function loadCSV(fileName, requiredColumns = []) {
  const response = await fetch(`/data/${fileName}`)
  if (!response.ok) {
    throw new Error(`Failed to load ${fileName}: ${response.status} ${response.statusText}`)
  }

  const result = Papa.parse(await response.text(), {
    header: true,
    skipEmptyLines: 'greedy',
    transformHeader: (header) => header.trim(),
  })
  if (result.errors.length > 0) {
    throw new Error(`CSV parsing errors in ${fileName}: ${result.errors.map((error) => error.message).join('; ')}`)
  }
  const headers = result.meta.fields || []
  const missingColumns = requiredColumns.filter((column) => !headers.includes(column))
  if (missingColumns.length > 0) {
    throw new Error(`${fileName} is missing required columns: ${missingColumns.join(', ')}`)
  }
  if (result.data.length === 0) throw new Error(`${fileName} contains no data rows`)
  return result.data
}
