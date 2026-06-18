import os
import json
import pandas as pd
from datetime import datetime
from typing import Optional, List, Dict
import glob
from Scrapers.AmazonScraper import AmazonScraper


class BatchAmazonScraper:
    """
    A class to scrape Amazon products in batches from multiple category files.
    Processes batch 0 from all files, then batch 1 from all files, etc.
    Supports resuming interrupted scraping sessions.
    """
    
    def __init__(
        self,
        batch_size: int,
        products_folder: str,
        destination_folder: str,
        temp_folder_name: Optional[str] = None,
        scraper_instance=AmazonScraper
    ):
        """
        Initialize the batch scraper.
        
        Args:
            batch_size: Number of products to scrape per batch
            products_folder: Folder containing product category files (.txt)
            destination_folder: Where to save scraped data
            temp_folder_name: Optional name of temporary folder (for resuming)
            scraper_instance: Instance of AmazonScraper class
        """
        self.batch_size = batch_size
        self.products_folder = products_folder
        self.destination_folder = destination_folder
        self.scraper = scraper_instance
        
        # Create destination folder if it doesn't exist
        os.makedirs(self.destination_folder, exist_ok=True)
        
        # Determine temp folder name
        if temp_folder_name:
            self.temp_folder = os.path.join(self.destination_folder, temp_folder_name)
            self.resuming = True
        else:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.temp_folder = os.path.join(self.destination_folder, f"temp_scrape_{timestamp}")
            self.resuming = False
        
        # Create temp folder
        os.makedirs(self.temp_folder, exist_ok=True)
        
        # Track progress - current batch index and file index
        self.progress_file = os.path.join(self.temp_folder, "progress.json")
        self.current_batch_index = 0
        self.current_file_index = 0
        
        # Load or initialize category data
        self.categories_data = []  # List of dicts with category info
        self._initialize_categories()
    
    def _load_progress(self) -> Dict:
        """Load progress from previous session if resuming."""
        if self.resuming and os.path.exists(self.progress_file):
            with open(self.progress_file, 'r') as f:
                return json.load(f)
        return {
            "current_batch_index": 0,
            "current_file_index": 0,
            "categories": {}
        }
    
    def _save_progress(self):
        """Save current progress."""
        progress_data = {
            "current_batch_index": self.current_batch_index,
            "current_file_index": self.current_file_index,
            "categories": {}
        }
        
        for cat_data in self.categories_data:
            progress_data["categories"][cat_data["name"]] = {
                "total_products": cat_data["total_products"],
                "total_batches": cat_data["total_batches"],
                "completed_batches": sorted(list(cat_data["completed_batches"]))  # Convert set to sorted list
            }
        
        with open(self.progress_file, 'w') as f:
            json.dump(progress_data, f, indent=2)
    
    def _get_category_files(self) -> List[str]:
        """Get all .txt files from products folder, sorted for consistency."""
        files = glob.glob(os.path.join(self.products_folder, "*.txt"))
        return sorted(files)  # Sort for consistent ordering
    
    def _read_products_from_file(self, filepath: str) -> List[str]:
        """Read products from a text file (one product per line)."""
        with open(filepath, 'r', encoding='utf-8') as f:
            products = [line.strip() for line in f if line.strip()]
        return products
    
    def _get_category_name(self, filepath: str) -> str:
        """Extract category name from file path."""
        return os.path.splitext(os.path.basename(filepath))[0]
    
    def _create_category_folder(self, category_name: str) -> str:
        """Create subfolder for category inside temp folder."""
        category_folder = os.path.join(self.temp_folder, category_name)
        os.makedirs(category_folder, exist_ok=True)
        return category_folder
    
    def _scan_existing_batches(self, category_folder: str) -> List[int]:
        """
        Scan folder for existing batch files and return list of batch indices.
        
        Returns:
            List of batch indices that have been completed
        """
        batch_files = glob.glob(os.path.join(category_folder, "batch_*.csv"))
        batch_numbers = []
        
        for batch_file in batch_files:
            basename = os.path.basename(batch_file)
            try:
                # Extract number from "batch_X.csv"
                batch_num = int(basename.split('_')[1].split('.')[0])
                batch_numbers.append(batch_num)
            except (IndexError, ValueError):
                continue
        
        return sorted(batch_numbers)
    
    def _initialize_categories(self):
        """Initialize category data structures."""
        category_files = self._get_category_files()
        
        if not category_files:
            print(f"[Warning: No .txt files found in {self.products_folder}]")
            return
        
        for category_file in category_files:
            category_name = self._get_category_name(category_file)
            category_folder = self._create_category_folder(category_name)
            products = self._read_products_from_file(category_file)
            total_products = len(products)
            total_batches = (total_products + self.batch_size - 1) // self.batch_size
            
            # Scan existing batches if resuming
            completed_batches = []
            if self.resuming:
                completed_batches = self._scan_existing_batches(category_folder)
            
            self.categories_data.append({
                "name": category_name,
                "file_path": category_file,
                "folder": category_folder,
                "products": products,
                "total_products": total_products,
                "total_batches": total_batches,
                "completed_batches": set(completed_batches)
            })
        
        # If resuming, determine where to start
        if self.resuming:
            self._determine_resume_point()
    
    def _determine_resume_point(self):
        """
        Scan all category folders to determine current batch and file index.
        Handles uneven batch counts across categories.
        """
        print("\nScanning existing files to determine resume point...")
        
        # Find the minimum batch index that hasn't been completed across all files
        max_batch_index = max(cat["total_batches"] for cat in self.categories_data)
        
        for batch_idx in range(max_batch_index):
            for file_idx, cat_data in enumerate(self.categories_data):
                # Skip if this category doesn't have this batch
                if batch_idx >= cat_data["total_batches"]:
                    continue
                
                # Check if this batch has been completed
                if batch_idx not in cat_data["completed_batches"]:
                    # Found the resume point
                    self.current_batch_index = batch_idx
                    self.current_file_index = file_idx
                    print(f"Resuming from batch {batch_idx}, file index {file_idx} ({cat_data['name']})")
                    return
        
        # If we get here, all batches are complete
        self.current_batch_index = max_batch_index
        self.current_file_index = 0
        print("All batches appear to be complete!")
    
    def _scrape_batch(self, products: List[str], category_name: str, batch_index: int) -> List[Dict]:
        """
        Scrape a batch of products.
        
        Args:
            products: List of product names to scrape
            category_name: Category name for logging
            batch_index: Index of current batch
            
        Returns:
            List of scraped product data
        """
        if self.scraper is None:
            # Mock scraping for testing
            print("    [Using mock data]")
            return [{"keyword": p, "title": f"Mock {p}", "price": "10.00", "category": category_name} for p in products]
        
        # Use actual scraper
        scraped_data = self.scraper().scrape_keywords(products, max_pages=1)
        return scraped_data
    
    def _save_batch(self, data: List[Dict], category_folder: str, batch_index: int):
        """Save batch data to CSV file."""
        if not data:
            print("    [Warning: No data to save for this batch]")
            return
        
        batch_file = os.path.join(category_folder, f"batch_{batch_index}.csv")
        df = pd.DataFrame(data)
        df.to_csv(batch_file, index=False)
        print(f"    Saved to {batch_file}")
    
    def _process_single_batch(self, cat_data: Dict, batch_index: int) -> bool:
        """
        Process a single batch for a category.
        
        Returns:
            True if batch was processed, False if already complete or doesn't exist
        """
        # Check if batch exists for this category
        if batch_index >= cat_data["total_batches"]:
            return False
        
        # Check if already completed
        if batch_index in cat_data["completed_batches"]:
            print(f"  [{cat_data['name']}] Batch {batch_index} already complete, skipping")
            return False
        
        # Calculate product range
        start_idx = batch_index * self.batch_size
        end_idx = min(start_idx + self.batch_size, cat_data["total_products"])
        batch_products = cat_data["products"][start_idx:end_idx]
        
        print(f"\n  [{cat_data['name']}] Batch {batch_index}/{cat_data['total_batches'] - 1} (products {start_idx + 1}-{end_idx}):")
        
        # Scrape batch
        batch_data = self._scrape_batch(batch_products, cat_data["name"], batch_index)
        
        # Save batch
        self._save_batch(batch_data, cat_data["folder"], batch_index)
        
        # Mark as completed
        cat_data["completed_batches"].add(batch_index)
        
        return True
    
    def merge_batches(self, cat_data: Dict) -> str:
        """
        Merge all batch files for a category into one CSV.
        
        Returns:
            Path to merged file
        """
        category_name = cat_data["name"]
        category_folder = cat_data["folder"]
        
        print(f"\n  Merging batches for category: {category_name}")
        
        batch_files = sorted(
            glob.glob(os.path.join(category_folder, "batch_*.csv")),
            key=lambda x: int(os.path.basename(x).split('_')[1].split('.')[0])
        )
        
        if not batch_files:
            print(f"    [Warning: No batch files found for {category_name}]")
            return ""
        
        # Read and concatenate all batches
        dfs = []
        for batch_file in batch_files:
            try:
                df = pd.read_csv(batch_file).drop_duplicates()
                dfs.append(df)
            except Exception as e:
                print(f"    [Error reading {batch_file}: {e}]")
        
        if not dfs:
            print(f"    [Warning: No valid data to merge for {category_name}]")
            return ""
        
        # Concatenate all dataframes
        merged_df = pd.concat(dfs, ignore_index=True)
        
        # Save merged file
        merged_file = os.path.join(self.destination_folder, f"{category_name}_complete.csv")
        merged_df.to_csv(merged_file, index=False)
        
        print(f"    Merged {len(batch_files)} batches into {merged_file}")
        print(f"    Total products: {len(merged_df)}")
        
        return merged_file
    
    def merge_all_data(self):
        """
        Merge all batch files into final CSV files.
        Can be called independently at any time without running the scraping process.
        Scans the temp folder for all category subfolders and merges their batches.
        """
        print("\n" + "="*60)
        print("MERGING ALL BATCH DATA")
        print("="*60)
        print(f"Temp folder: {self.temp_folder}")
        print(f"Destination folder: {self.destination_folder}")
        print("="*60)
        
        if not os.path.exists(self.temp_folder):
            print(f"\n[Error: Temp folder does not exist: {self.temp_folder}]")
            return
        
        # Get all subdirectories in temp folder (category folders)
        category_folders = [
            d for d in os.listdir(self.temp_folder)
            if os.path.isdir(os.path.join(self.temp_folder, d))
        ]
        
        if not category_folders:
            print("\n[Warning: No category folders found in temp folder]")
            return
        
        print(f"\nFound {len(category_folders)} category folders to merge")
        
        merged_files = []
        
        for category_name in sorted(category_folders):
            category_folder = os.path.join(self.temp_folder, category_name)
            
            # Create a temporary cat_data dict for merging
            cat_data = {
                "name": category_name,
                "folder": category_folder
            }
            
            try:
                merged_file = self.merge_batches(cat_data)
                if merged_file:
                    merged_files.append(merged_file)
            except Exception as e:
                print(f"\n[Error merging {category_name}: {e}]")
                import traceback
                traceback.print_exc()
        
        print("\n" + "="*60)
        print("MERGING COMPLETE!")
        print("="*60)
        print(f"\nMerged {len(merged_files)} categories")
        print(f"Files saved in: {self.destination_folder}")
        
        if merged_files:
            print("\nMerged files:")
            for merged_file in merged_files:
                print(f"  - {os.path.basename(merged_file)}")
        
        return merged_files
    
    def run(self):
        """
        Run the batch scraping process.
        Processes batch 0 from all files, then batch 1 from all files, etc.
        """
        print("\n" + "="*60)
        print("BATCH AMAZON SCRAPER - ROUND ROBIN MODE")
        print("="*60)
        print(f"Batch size: {self.batch_size}")
        print(f"Products folder: {self.products_folder}")
        print(f"Destination folder: {self.destination_folder}")
        print(f"Temp folder: {self.temp_folder}")
        print(f"Resuming: {self.resuming}")
        print("="*60)
        
        if not self.categories_data:
            print("\n[Error: No category files to process]")
            return
        
        print(f"\nFound {len(self.categories_data)} category files:")
        for cat_data in self.categories_data:
            print(f"  - {cat_data['name']}: {cat_data['total_products']} products, {cat_data['total_batches']} batches")
        
        # Determine maximum number of batches across all categories
        max_batches = max(cat["total_batches"] for cat in self.categories_data)
        
        print(f"\nStarting from batch {self.current_batch_index}, file index {self.current_file_index}")
        print("="*60)
        
        # Process batches round-robin style
        for batch_idx in range(self.current_batch_index, max_batches):
            print(f"\n{'='*60}")
            print(f"PROCESSING BATCH {batch_idx}")
            print(f"{'='*60}")
            
            # Determine starting file index for this batch
            start_file_idx = self.current_file_index if batch_idx == self.current_batch_index else 0
            
            # Process this batch for all categories (starting from current file index)
            for file_idx in range(start_file_idx, len(self.categories_data)):
                cat_data = self.categories_data[file_idx]
                
                # Update current position
                self.current_batch_index = batch_idx
                self.current_file_index = file_idx
                
                # Process batch
                self._process_single_batch(cat_data, batch_idx)
                
                # Save progress after each batch
                self._save_progress()
            
            # Reset file index for next batch
            self.current_file_index = 0
        
        # Merge all batches for each category
        print("\n" + "="*60)
        print("MERGING BATCHES")
        print("="*60)
        
        for cat_data in self.categories_data:
            self.merge_batches(cat_data)
        
        print("\n" + "="*60)
        print("SCRAPING COMPLETE!")
        print("="*60)
        print(f"\nAll merged files saved in: {self.destination_folder}")
        print(f"Temporary files in: {self.temp_folder}")
        print("\nSummary:")
        for cat_data in self.categories_data:
            completed = len(cat_data["completed_batches"])
            total = cat_data["total_batches"]
            print(f"  {cat_data['name']}: {completed}/{total} batches completed")

