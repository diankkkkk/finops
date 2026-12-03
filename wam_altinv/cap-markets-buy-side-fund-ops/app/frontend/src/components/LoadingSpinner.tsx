export default function LoadingSpinner() {
  return (
    <div className="card p-12 flex items-center justify-center">
      <div className="flex flex-col items-center gap-3">
        <div className="w-8 h-8 border-3 border-acorn-500 border-t-transparent rounded-full animate-spin" />
        <p className="text-sm text-gray-500">Loading data...</p>
      </div>
    </div>
  );
}
